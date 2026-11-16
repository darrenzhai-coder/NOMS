"""多服务写路由组件测试（D-03、ADR-0006 §2/§3）。

覆盖：
1. 多服务模式下 api 装配标记为只读，不持写队列；
2. 业务写经回环契约转发到 writer（操作白名单 + 强类型载荷）；
3. writer 不可达时写请求返回 503，绝不静默本地写；
4. 未知操作被契约枚举拒绝；
5. 单进程模式仍可本地写。
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.auth_repository import AuthRepository
from nom.adapters.clock_system import SystemClock
from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.adapters.rng_system import SystemRng
from nom.adapters.warning_readonly import ReadonlyWarningRepository
from nom.adapters.write_queue import SqliteWriteQueue
from nom.api.app import create_app
from nom.application.audit_service import AuditService
from nom.application.config import AppConfig, DataConfig, PlatformConfig, Settings
from nom.db.schema import upgrade_to_head
from nom.domain.audit import AuditRecord
from nom.domain.auth import hash_password
from nom.services.contracts import WriteAck, WriteOperation, WriteRequest
from nom.services.forwarding import (
    ForwardingUserRepository,
    ForwardingWarningRepository,
    make_readonly_audit_repository,
)
from nom.services.loopback import LoopbackWriteClient

pytestmark = pytest.mark.component


def _settings(tmp_path: Path, db_path: Path) -> Settings:
    return Settings(
        app=AppConfig(listen_port=8110, open_browser="never"),
        data=DataConfig(db_path=db_path),
        platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False),
    )


def _ack(operation: WriteOperation, value: int | None = None) -> httpx.Response:
    body = WriteAck(operation=operation, record_id=0, value=value).model_dump(mode="json")
    return httpx.Response(200, json=body)


class _Recorder:
    """记录转发请求的假传输。"""

    def __init__(self, response: httpx.Response | Exception) -> None:
        self.requests: list[dict[str, object]] = []
        self._response = response

    def __call__(self, url: str, payload: dict[str, object], timeout: float) -> httpx.Response:
        self.requests.append({"url": url, "payload": payload, "timeout": timeout})
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


def _readonly_user_repo(db_path: Path, client: LoopbackWriteClient) -> ForwardingUserRepository:
    return ForwardingUserRepository(
        readonly=AuthRepository(db_path, readonly=True),
        client=client,
    )


def test_service_mode_api_is_readonly(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    settings = _settings(tmp_path, db_path)
    client = LoopbackWriteClient(
        "http://127.0.0.1:8090", post_fn=_Recorder(_ack(WriteOperation.USER_RESET_FAILED))
    )
    app = create_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        clock=SystemClock(),
        rng=SystemRng(),
        auth_repository=_readonly_user_repo(db_path, client),
        audit=AuditService(writer=client, clock=SystemClock()),
        audit_reader=make_readonly_audit_repository(db_path),
        service_name="nom-api",
        service_mode=True,
    )
    assert app.state.db_access == "readonly"
    assert not hasattr(app.state, "write_queue")
    # 未注入运维服务时，api 不得自行构造写仓储。
    assert not any(getattr(route, "path", "").startswith("/api/operations") for route in app.routes)


def test_user_write_is_forwarded_to_writer(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    recorder = _Recorder(_ack(WriteOperation.USER_INCREMENT_FAILED, value=2))
    client = LoopbackWriteClient("http://127.0.0.1:8090", post_fn=recorder)
    repo = _readonly_user_repo(db_path, client)

    attempts = repo.increment_failed_attempts("u-1", SystemClock().now_utc())

    assert attempts == 2
    assert len(recorder.requests) == 1
    payload = recorder.requests[0]["payload"]
    assert payload["operation"] == "user.increment_failed"
    assert json.loads(payload["payload_json"])["user_id"] == "u-1"


def test_warning_write_is_forwarded_to_writer(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    recorder = _Recorder(_ack(WriteOperation.WARNING_SAVE))
    client = LoopbackWriteClient("http://127.0.0.1:8090", post_fn=recorder)
    repo = ForwardingWarningRepository(
        readonly=ReadonlyWarningRepository(db_path),
        client=client,
        clock=SystemClock(),
    )
    record = _warning_record()
    repo.save(record)

    payload = recorder.requests[0]["payload"]
    assert payload["operation"] == "warning.save"
    assert json.loads(payload["payload_json"])["id"] == "w-1"


def _warning_record():
    from nom.domain.warning import WarningRecord, WarningStatus

    now = SystemClock().now_utc()
    return WarningRecord(
        id="w-1",
        equipment_id="eq-1",
        sensor_id="s-1",
        type="temperature",
        severity="high",
        message="超温",
        status=WarningStatus.ACTIVE,
        created_at=now,
    )


def _post_login(app, username: str, password: str) -> httpx.Response:
    async def _run() -> httpx.Response:
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12345))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            return await http.post(
                "/api/auth/login", json={"username": username, "password": password}
            )

    return asyncio.run(_run())


def test_writer_unreachable_returns_503(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    salt = b"\x01" * 32
    AuthRepository(db_path).create_user(
        id="u-1",
        username="operator",
        password_hash=hash_password("Operator@123", salt),
        salt=salt.hex(),
        role="operator",
        is_first_login=False,
        now=SystemClock().now_utc(),
    )
    recorder = _Recorder(httpx.ConnectError("writer down"))
    client = LoopbackWriteClient("http://127.0.0.1:8090", post_fn=recorder)
    settings = _settings(tmp_path, db_path)
    app = create_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        clock=SystemClock(),
        rng=SystemRng(),
        auth_repository=_readonly_user_repo(db_path, client),
        audit=AuditService(writer=client, clock=SystemClock()),
        audit_reader=make_readonly_audit_repository(db_path),
        service_name="nom-api",
        service_mode=True,
    )

    response = _post_login(app, "operator", "wrong-password")

    assert response.status_code == 503
    assert response.json()["code"] == 503
    # 失败计数必须经 writer，本地库不得被写入。
    row = AuthRepository(db_path, readonly=True).get_user_by_username("operator")
    assert row is not None and row.failed_attempts == 0


def test_unknown_operation_rejected() -> None:
    with pytest.raises(ValidationError):
        WriteRequest.model_validate({"operation": "equipment.delete"})
    with pytest.raises(ValidationError):
        WriteRequest.model_validate(
            {"operation": "user.create", "payload_json": "{}", "sql": "DROP TABLE users"}
        )


def test_single_process_mode_still_writes_locally(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    settings = _settings(tmp_path, db_path)
    assert (
        create_app(
            settings=settings,
            platform=FakePlatform(),
            idgen=UuidIdGen(),
            service_mode=False,
        ).state.db_access
        == "readwrite"
    )

    queue = SqliteWriteQueue(db_path, max_size=8, timeout_ms=500)
    try:
        repository = SqliteAuditRepository(db_path, submit=queue.submit)
        record = AuditRecord(
            ts=SystemClock().now_utc().isoformat(),
            actor="tester",
            role="admin",
            action="EXPORT",
            target_type="report_export",
            target_id="r-1",
            result="success",
            request_id="req-1",
            detail_json="{}",
        )
        assert repository.append(record) > 0
        assert len(repository.list_entries()) == 1
    finally:
        queue.close()
