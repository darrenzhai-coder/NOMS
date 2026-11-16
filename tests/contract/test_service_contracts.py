"""进程间契约测试（D-03、ADR-0006 §2/§3）。

断言：
1. 契约模型拒绝未知字段与非法操作（最小权限白名单）；
2. 端口表与写权限仅 ``writer`` 一项；
3. 只读服务不挂写方法、不创建写队列，``db_access == "readonly"``；
4. ``nom-writer`` 内部写接口只接受回环来源，且 ``DELETE`` 返回 405；
5. ``/health`` 与 ``/api/health`` 共用同一探测结果。
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.clock_system import SystemClock
from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.adapters.write_queue import SqliteWriteQueue
from nom.application.config import AppConfig, DataConfig, PlatformConfig, Settings
from nom.application.readonly_data_service import ReadonlyDataService
from nom.application.self_check import CheckItem, summarize
from nom.db.schema import upgrade_to_head
from nom.ports.readonly_data import EquipmentRecord
from nom.services.apps import create_readonly_service_app, create_writer_service_app
from nom.services.contracts import (
    INTERNAL_API_VERSION,
    AuditRecordPayload,
    ServiceHealth,
    WriteAck,
    WriteOperation,
    WriteRequest,
)
from nom.services.registry import SERVICE_SPECS, get_spec

pytestmark = pytest.mark.contract


class _StubReadonlyRepo:
    """只读仓储替身（不打开任何连接）。"""

    def list_equipment(self, *, system_id, code, name, offset, limit):
        record = EquipmentRecord("e1", "sys", "C1", "设备一", "2026-01-01", "2026-01-01")
        return (record,), 1

    def get_equipment(self, equipment_id: str):
        return None

    def query_time_series(self, **_kwargs):
        return (), 0

    def query_quality(self, **_kwargs):
        return (), 0


def _settings(tmp_path: Path, db_path: Path) -> Settings:
    return Settings(
        app=AppConfig(listen_port=8091),
        data=DataConfig(db_path=db_path),
        platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False),
    )


def _collect_ok():
    return summarize((CheckItem("config", True, "ok"),))


def _collect_bad():
    return summarize((CheckItem("config", False, "bad"),))


def _request(app, method: str, path: str, *, client=("127.0.0.1", 12345), json=None):
    async def _run():
        transport = httpx.ASGITransport(app=app, client=client)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            return await http.request(method, path, json=json)

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# 契约模型
# ---------------------------------------------------------------------------


def test_write_request_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        WriteRequest.model_validate(
            {"operation": "audit.append", "audit": None, "sql": "DROP TABLE x"}
        )


def test_write_request_rejects_unknown_operation() -> None:
    with pytest.raises(ValidationError):
        WriteRequest.model_validate({"operation": "equipment.delete"})


def test_write_ack_and_health_contract_versions() -> None:
    ack = WriteAck(operation=WriteOperation.AUDIT_APPEND, record_id=3)
    assert ack.api_version == INTERNAL_API_VERSION
    health = ServiceHealth(
        service="writer",
        port=8090,
        status="ok",
        version="0.2.0",
    )
    assert health.model_dump()["api_version"] == "v1"
    assert health.checks == ()


# ---------------------------------------------------------------------------
# 端口表与写权限
# ---------------------------------------------------------------------------


def test_registry_has_five_unique_services_with_adr_ports() -> None:
    assert [spec.name for spec in SERVICE_SPECS] == [
        "api",
        "writer",
        "rules",
        "model",
        "report",
    ]
    assert [spec.default_port for spec in SERVICE_SPECS] == [8080, 8090, 8091, 8092, 8093]
    ports = [spec.default_port for spec in SERVICE_SPECS]
    assert len(ports) == len(set(ports))


def test_only_writer_has_write_permission() -> None:
    writers = [spec.name for spec in SERVICE_SPECS if spec.writable]
    assert writers == ["writer"]
    assert get_spec("api").loopback_only is False
    assert all(spec.loopback_only for spec in SERVICE_SPECS if spec.name != "api")


# ---------------------------------------------------------------------------
# 只读服务
# ---------------------------------------------------------------------------


def test_readonly_service_has_no_write_surface(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    settings = _settings(tmp_path, db_path)
    app = create_readonly_service_app(
        service_name="rules",
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        port=8091,
        readonly_service=ReadonlyDataService(_StubReadonlyRepo()),
        collect=_collect_ok,
    )
    assert app.state.db_access == "readonly"
    assert not hasattr(app.state, "write_queue")
    health = _request(app, "GET", "/health")
    assert health.status_code == 200
    assert health.json()["service"] == "rules"
    assert _request(app, "GET", "/api/v1/data/equipment").status_code in {200, 503}
    assert _request(app, "POST", "/api/v1/data/equipment").status_code == 405
    # 只读服务不暴露任何内部写接口（404/405 均表示不可写）。
    assert _request(app, "POST", "/internal/v1/writes", json={}).status_code in {404, 405}


def test_readonly_service_health_reflects_shared_probe(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    settings = _settings(tmp_path, db_path)
    app = create_readonly_service_app(
        service_name="model",
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        port=8092,
        readonly_service=ReadonlyDataService(_StubReadonlyRepo()),
        collect=_collect_bad,
    )
    health = _request(app, "GET", "/health")
    api_health = _request(app, "GET", "/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert api_health.status_code == 503
    assert api_health.json()["data"]["status"] == "degraded"


# ---------------------------------------------------------------------------
# 写服务
# ---------------------------------------------------------------------------


def _writer_app(tmp_path: Path, *, client_port: int = 8090):
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    settings = _settings(tmp_path, db_path)
    queue = SqliteWriteQueue(db_path, max_size=8, timeout_ms=500)
    repository = SqliteAuditRepository(db_path, submit=queue.submit)
    app = create_writer_service_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        audit_repository=repository,
        port=client_port,
        collect=_collect_ok,
    )
    return app, queue, repository, db_path


def test_writer_appends_audit_via_internal_contract(tmp_path: Path) -> None:
    app, queue, repository, _db_path = _writer_app(tmp_path)
    try:
        body = WriteRequest(
            operation=WriteOperation.AUDIT_APPEND,
            audit=AuditRecordPayload(
                ts=SystemClock().now_utc().isoformat(),
                action="EXPORT",
                actor="tester",
                role="admin",
                target_type="report_export",
                target_id="r-1",
                detail_json="{}",
            ),
        ).model_dump()
        response = _request(app, "POST", "/internal/v1/writes", json=body)
        assert response.status_code == 200
        ack = WriteAck.model_validate(response.json())
        assert ack.record_id > 0
        assert len(repository.list_entries()) == 1
    finally:
        queue.close()


def test_writer_returns_405_for_delete(tmp_path: Path) -> None:
    app, queue, _repository, _db_path = _writer_app(tmp_path)
    try:
        assert _request(app, "DELETE", "/internal/v1/writes").status_code == 405
        assert _request(app, "DELETE", "/internal/v1/audit").status_code == 404
    finally:
        queue.close()


def test_writer_rejects_non_loopback_client(tmp_path: Path) -> None:
    app, queue, _repository, _db_path = _writer_app(tmp_path)
    try:
        response = _request(
            app,
            "GET",
            "/internal/v1/service",
            client=("10.0.0.9", 4444),
        )
        assert response.status_code == 403
        assert response.json()["code"] == 403
    finally:
        queue.close()


def test_writer_rejects_missing_audit_payload(tmp_path: Path) -> None:
    app, queue, _repository, _db_path = _writer_app(tmp_path)
    try:
        body = WriteRequest(operation=WriteOperation.AUDIT_APPEND).model_dump()
        response = _request(app, "POST", "/internal/v1/writes", json=body)
        assert response.status_code == 400
    finally:
        queue.close()
