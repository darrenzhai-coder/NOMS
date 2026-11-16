"""服务化运行时的故障隔离与只读约束（D-02/D-03、ADR-0006 §5）。

单进程测试无法替代真实多进程验证；此处断言装配层硬约束：
- 只读服务不创建写队列、``db_access == "readonly"``；
- 只读服务在数据库缺失时拒绝启动（依赖 nom-writer 先启）；
- 写服务不可达时回环客户端返回 ``AppError(UNAVAILABLE)`` 而非挂起；
- 监听失败只返回本服务退出码，不影响其他服务装配。
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from nom.adapters.platform_fake import FakePlatform
from nom.application.config import AppConfig, DataConfig, PlatformConfig, Settings
from nom.application.errors import AppError, ErrorCode
from nom.domain.audit import AuditRecord
from nom.self_check_runner import collect_checks
from nom.services.contracts import WriteOperation, WriteRequest
from nom.services.loopback import LoopbackWriteClient
from nom.services.runner import (
    EXIT_FAILED,
    ServiceStartupError,
    _run_uvicorn,
    build_runtime,
)

pytestmark = pytest.mark.component


def _settings(tmp_path: Path, *, db_path: Path | None = None) -> Settings:
    resolved = db_path or (tmp_path / "db" / "nom.db")
    return Settings(
        app=AppConfig(listen_port=8091),
        data=DataConfig(db_path=resolved, ts_dir=tmp_path / "ts"),
        platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False),
        external_sources=_no_external(),
    )


def _no_external():
    from nom.application.config import ExternalSourcesConfig

    return ExternalSourcesConfig()


def _env(tmp_path: Path):
    """启动 writer 完成建库，返回 settings 与已关闭的 writer runtime。"""
    settings = _settings(tmp_path)
    writer = build_runtime("writer", settings)
    try:
        assert writer.queue is not None
        assert writer.app.state.db_access == "readwrite"  # type: ignore[attr-defined]
        assert settings.data.db_path.is_file()
    finally:
        writer.close()
    return settings


def _health(app, path: str = "/health"):
    async def _run():
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12345))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            return await http.get(path)

    return asyncio.run(_run())


def test_writer_runtime_persists_database_and_queue(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    runtime = build_runtime("writer", settings)
    try:
        assert runtime.queue is not None
        assert settings.data.db_path.is_file()
        assert any(
            item.name == "db" for item in collect_checks(settings, platform=FakePlatform()).items
        )
    finally:
        runtime.close()


def test_readonly_services_have_no_write_queue(tmp_path: Path) -> None:
    settings = _env(tmp_path)
    for name in ("rules", "model", "report"):
        runtime = build_runtime(name, settings)
        try:
            assert runtime.queue is None, f"{name} 不得持有写队列"
            assert runtime.app.state.db_access == "readonly"  # type: ignore[attr-defined]
            assert _health(runtime.app).status_code == 200
        finally:
            runtime.close()


def test_stopping_one_readonly_service_keeps_others_healthy(tmp_path: Path) -> None:
    settings = _env(tmp_path)
    runtimes = {name: build_runtime(name, settings) for name in ("rules", "model", "report")}
    try:
        # 模拟 rules 进程退出：关闭其资源后其余服务仍健康（进程级隔离的装配层断言）。
        runtimes["rules"].close()
        assert _health(runtimes["model"].app).status_code == 200
        assert _health(runtimes["report"].app).status_code == 200
    finally:
        for name in ("model", "report"):
            runtimes[name].close()


def test_readonly_service_refuses_without_database(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with pytest.raises(ServiceStartupError):
        build_runtime("rules", settings)


def test_loopback_client_reports_unavailable() -> None:
    client = LoopbackWriteClient("http://127.0.0.1:1", timeout_s=0.2)
    record = AuditRecord(
        ts="2026-11-10T00:00:00Z",
        actor="tester",
        role="admin",
        action="EXPORT",
        target_type="report_export",
        target_id="r-1",
        result="success",
        request_id="req-1",
        detail_json="{}",
    )
    with pytest.raises(AppError) as exc:
        client.append(record)
    assert exc.value.code is ErrorCode.UNAVAILABLE


def test_loopback_client_validates_request_before_sending() -> None:
    client = LoopbackWriteClient("http://127.0.0.1:1", timeout_s=0.2)
    with pytest.raises(AppError) as exc:
        client.submit(WriteRequest(operation=WriteOperation.AUDIT_APPEND))
    assert exc.value.code is ErrorCode.UNAVAILABLE


def test_listen_failure_is_isolated_to_service(monkeypatch) -> None:
    def _boom(*_args, **_kwargs):
        raise OSError("address already in use")

    monkeypatch.setattr("uvicorn.run", _boom)
    assert _run_uvicorn(object(), "127.0.0.1", 8091) == EXIT_FAILED
