"""``GET /api/health``：与 ``--check`` 共用自检实现（C-OBS-02/07、F-SYS-04）。

匿名访问只返回“是否可用 + 版本”，不暴露路径、主机信息与失败细节；
持有只读探针令牌（``NOM_PROBE_TOKEN``）的调用方可获得完整明细。
"""

from __future__ import annotations

import hmac
import logging
from collections.abc import Callable

from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool

from nom.api.schemas.envelope import Envelope
from nom.api.schemas.health import HealthCheckItem, ServiceHealth
from nom.application.config import Settings
from nom.application.errors import ErrorCode
from nom.application.self_check import CheckReport
from nom.ports.platform import Platform

__all__ = [
    "PROBE_TOKEN_HEADER",
    "build_health_payload",
    "create_health_router",
    "create_service_health_router",
]

_LOGGER = logging.getLogger("nom.api.health")

PROBE_TOKEN_HEADER = "X-Probe-Token"


def _authorized(request: Request, probe_token: str | None) -> bool:
    """判断是否可返回完整自检明细。"""
    if not probe_token:
        return False
    supplied = request.headers.get(PROBE_TOKEN_HEADER, "")
    return bool(supplied) and hmac.compare_digest(supplied, probe_token)


def build_health_payload(
    report: CheckReport,
    settings: Settings,
    platform: Platform,
    *,
    detailed: bool,
) -> dict[str, object]:
    """构造 health 数据体；匿名响应做字段裁剪。"""
    checks: dict[str, object] = {}
    for item in report.items:
        checks[item.name] = {"ok": item.ok, "detail": item.detail} if detailed else {"ok": item.ok}
    payload: dict[str, object] = {
        "status": "ok" if report.ok else "degraded",
        "version": settings.app.version,
        "checks": checks,
    }
    if detailed:
        payload["platform"] = platform.os_tag()
        payload["arch"] = platform.arch()
        payload["data_dir"] = str(settings.platform.data_dir)
    return payload


def create_health_router(
    *,
    settings: Settings,
    platform: Platform,
    collect: Callable[[], CheckReport],
    probe_token: str | None,
) -> APIRouter:
    """创建 health 路由；``collect`` 必须与 ``--check`` 使用同一实现。"""
    router = APIRouter(tags=["系统"])

    @router.get(
        "/api/health",
        response_model=Envelope,
        summary="健康检查",
        description="只读自检；与命令行 --check 使用同一套探测实现。",
    )
    async def health(request: Request, response: Response) -> Envelope:
        """返回服务可用性与各检查项状态。

        示例响应（匿名）::

            {"code": 200, "message": "ok",
             "data": {"status": "ok", "version": "1.2.0",
                      "checks": {"data_dir": {"ok": true}}},
             "request_id": "..."}
        """
        report = await run_in_threadpool(collect)
        detailed = _authorized(request, probe_token)
        payload = build_health_payload(report, settings, platform, detailed=detailed)
        if not report.ok:
            response.status_code = int(ErrorCode.UNAVAILABLE)
            _LOGGER.warning("健康检查未通过：%s", [item.name for item in report.failures])
            return Envelope.failure(ErrorCode.UNAVAILABLE, data=payload)
        return Envelope.success(payload)

    return router


def create_service_health_router(
    *,
    service_name: str,
    port: int,
    settings: Settings,
    collect: Callable[[], CheckReport],
):
    """创建 ``GET /health``：每个服务进程的统一探针端点（D-02）。

    与 ``/api/health`` 共用同一 ``collect``（即 ``nom --check`` 的实现）。
    """
    router = APIRouter(tags=["系统"])

    @router.get("/health", response_model=ServiceHealth, summary="服务健康检查")
    def health() -> ServiceHealth:
        report = collect()
        return ServiceHealth(
            service=service_name,
            port=port,
            status="ok" if report.ok else "degraded",
            version=settings.app.version,
            checks=tuple(HealthCheckItem(name=item.name, ok=item.ok) for item in report.items),
        )

    return router
