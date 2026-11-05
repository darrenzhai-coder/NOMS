"""API 组件测试：统一信封、request_id、健康检查、异常处理与指标。

使用 ``httpx.ASGITransport`` 直接驱动 ASGI 应用，不占用回环端口，
因此在禁止本机网络的沙箱与 CI 容器中同样可运行。
"""

from __future__ import annotations

import socket
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.api.app import create_app
from nom.application.config import AppConfig, PlatformConfig, Settings
from nom.application.errors import AppError, ErrorCode
from nom.application.self_check import CheckItem, summarize


def _loopback_available() -> bool:
    """探测本机是否允许回环套接字（anyio 运行测试需要事件循环）。

    注意：Windows 上 ``socket.socketpair()`` 返回**元组**而不是支持上下文
    管理的对象，因此必须解包后显式关闭，不能用 ``with socket.socketpair()``。
    """
    try:
        left, right = socket.socketpair()
    except OSError:
        return False
    left.close()
    right.close()
    return True


pytestmark = [
    pytest.mark.component,
    pytest.mark.anyio,
    pytest.mark.skipif(
        not _loopback_available(),
        reason="当前沙箱禁止回环套接字，HTTP 组件测试需在允许本机网络的环境执行",
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    """仅在 asyncio 后端上运行（与生产运行时一致）。"""
    return "asyncio"


def _build(
    tmp_path: Path,
    *,
    items: tuple[CheckItem, ...] = (CheckItem("config", True, "ok"),),
    probe_token: str | None = None,
) -> FastAPI:
    settings = Settings(
        platform=PlatformConfig(data_dir=tmp_path),
        app=AppConfig(probe_token=probe_token),
    )
    return create_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        collect=lambda: summarize(items),
    )


async def _request(
    app: FastAPI,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, str] | None = None,
    raise_app_exceptions: bool = False,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=raise_app_exceptions)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, headers=headers, params=params)


async def test_health_returns_unified_envelope(tmp_path: Path) -> None:
    app = _build(tmp_path)
    response = await _request(app, "/api/health")
    assert response.status_code == 200

    body = response.json()
    assert set(body) == {"code", "message", "data", "request_id"}
    assert body["code"] == 200
    assert body["data"]["status"] == "ok"
    assert body["data"]["checks"]["config"] == {"ok": True}
    assert response.headers["X-Request-ID"] == body["request_id"]


async def test_health_trims_details_for_anonymous_callers(tmp_path: Path) -> None:
    app = _build(tmp_path)
    checks = (await _request(app, "/api/health")).json()["data"]["checks"]
    assert "detail" not in checks["config"]


async def test_health_returns_full_details_with_probe_token(tmp_path: Path) -> None:
    app = _build(tmp_path, probe_token="probe-secret")
    response = await _request(app, "/api/health", headers={"X-Probe-Token": "probe-secret"})
    data = response.json()["data"]
    assert data["checks"]["config"]["detail"] == "ok"
    assert data["platform"] == "linux"
    assert "data_dir" in data


async def test_health_rejects_wrong_probe_token(tmp_path: Path) -> None:
    app = _build(tmp_path, probe_token="probe-secret")
    data = (await _request(app, "/api/health", headers={"X-Probe-Token": "wrong"})).json()["data"]
    assert "detail" not in data["checks"]["config"]


async def test_health_returns_503_when_a_check_fails(tmp_path: Path) -> None:
    app = _build(tmp_path, items=(CheckItem("data_dir", False, "不可写"),))
    response = await _request(app, "/api/health")
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == 503
    assert body["data"]["status"] == "degraded"


async def test_request_id_is_passed_through_when_valid(tmp_path: Path) -> None:
    app = _build(tmp_path)
    response = await _request(app, "/api/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"
    assert response.json()["request_id"] == "abc-123"


async def test_invalid_request_id_is_replaced(tmp_path: Path) -> None:
    app = _build(tmp_path)
    response = await _request(app, "/api/health", headers={"X-Request-ID": "bad id!"})
    generated = response.headers["X-Request-ID"]
    assert generated != "bad id!"
    assert len(generated) == 32


async def test_metrics_exposes_http_counters(tmp_path: Path) -> None:
    app = _build(tmp_path)
    await _request(app, "/api/health")
    text = (await _request(app, "/metrics")).text
    assert "nom_http_requests_total" in text
    assert "nom_http_request_duration_seconds_sum" in text
    assert "nom_app_info" in text


async def test_app_error_is_converted_to_envelope(tmp_path: Path) -> None:
    app = _build(tmp_path)

    @app.get("/api/_conflict")
    async def _conflict() -> dict[str, str]:
        raise AppError(ErrorCode.CONFLICT, "版本冲突")

    response = await _request(app, "/api/_conflict")
    assert response.status_code == 409
    assert response.json()["code"] == 409
    assert response.json()["message"] == "版本冲突"
    assert response.json()["request_id"]


async def test_validation_error_is_400(tmp_path: Path) -> None:
    app = _build(tmp_path)

    @app.get("/api/_echo")
    async def _echo(n: int) -> dict[str, int]:
        return {"n": n}

    response = await _request(app, "/api/_echo", params={"n": "abc"})
    assert response.status_code == 400
    assert response.json()["code"] == 400


async def test_unexpected_error_returns_500_with_request_id(tmp_path: Path) -> None:
    app = _build(tmp_path)

    @app.get("/api/_boom")
    async def _boom() -> dict[str, str]:
        raise RuntimeError("boom")

    response = await _request(app, "/api/_boom")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == 500
    assert body["request_id"]
