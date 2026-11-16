"""各服务的最小 FastAPI 应用工厂（D-02、ADR-0006 §1/§5）。

职责边界：
- 所有服务暴露 ``GET /health`` 与 ``GET /api/health``，二者与
  ``nom --check`` 共用同一探测实现（C-OBS-07）。
- 只读服务只挂载只读路由，且 ``app.state.db_access == "readonly"``。
- ``nom-writer`` 是唯一暴露内部写接口的进程，且仅接受回环来源。
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from nom.api.errors_handlers import register_exception_handlers
from nom.api.middleware import RequestContextMiddleware
from nom.api.routes.health import create_health_router, create_service_health_router
from nom.api.routes.readonly_data import create_readonly_data_router
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.application.metrics import MetricsRegistry
from nom.application.readonly_data_service import ReadonlyDataService
from nom.application.self_check import CheckReport
from nom.domain.audit import AuditRecord
from nom.ports.audit import AuditWriter
from nom.ports.idgen import IdGen
from nom.ports.platform import Platform
from nom.services.contracts import WriteAck, WriteOperation, WriteRequest
from nom.services.write_handlers import WriterDispatcher

__all__ = ["create_readonly_service_app", "create_writer_service_app"]

_LOGGER = logging.getLogger("nom.services.apps")


def _base_app(service_name: str, settings: Settings, title_suffix: str) -> FastAPI:
    app = FastAPI(
        title=f"{settings.app.name} {title_suffix}",
        version=settings.app.version,
        description="服务内部接口；仅提供辅助决策，不生成生产控制指令。",
    )
    app.state.settings = settings
    app.state.service_name = service_name
    return app


def _mount_health(
    app: FastAPI,
    *,
    service_name: str,
    port: int,
    settings: Settings,
    platform: Platform,
    collect: Callable[[], CheckReport],
) -> None:
    """挂载 ``/health`` 与 ``/api/health``（同一 ``collect`` 实现）。"""
    app.include_router(
        create_health_router(
            settings=settings,
            platform=platform,
            collect=collect,
            probe_token=settings.app.probe_token,
        )
    )
    app.include_router(
        create_service_health_router(
            service_name=service_name,
            port=port,
            settings=settings,
            collect=collect,
        )
    )


def _install_loopback_guard(app: FastAPI) -> None:
    """拒绝非回环来源访问 ``/internal/**``（内部接口不对外暴露）。"""

    @app.middleware("http")
    async def _guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.url.path.startswith("/internal/"):
            client = request.client
            host = client.host if client is not None else ""
            if host and host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
                _LOGGER.warning("拒绝非回环内部请求：%s <- %s", request.url.path, host)
                payload = {
                    "code": int(ErrorCode.FORBIDDEN),
                    "message": "内部接口仅允许回环访问",
                    "data": None,
                    "request_id": getattr(request.state, "request_id", ""),
                }
                return JSONResponse(status_code=403, content=payload)
        return await call_next(request)


def create_writer_service_app(
    *,
    settings: Settings,
    platform: Platform,
    idgen: IdGen,
    audit_repository: AuditWriter,
    port: int,
    collect: Callable[[], CheckReport],
    dispatcher: WriterDispatcher | None = None,
) -> FastAPI:
    """创建 ``nom-writer`` 应用：唯一写者 + 内部写接口。

    内部写接口只接受白名单操作，不接受任意 SQL 或表名；
    未注册 ``DELETE`` 方法，``DELETE /internal/v1/audit`` 由框架返回 405。
    """

    app = _base_app("writer", settings, "写队列服务")
    app.state.db_access = "readwrite"
    app.state.audit_writer = audit_repository
    registry = MetricsRegistry()
    app.add_middleware(RequestContextMiddleware, idgen=idgen, metrics=registry)
    register_exception_handlers(app)
    _install_loopback_guard(app)
    _mount_health(
        app,
        service_name="writer",
        port=port,
        settings=settings,
        platform=platform,
        collect=collect,
    )

    @app.post("/internal/v1/writes", response_model=WriteAck, summary="内部写接口")
    def submit_write(request: WriteRequest) -> WriteAck:
        if request.operation is not WriteOperation.AUDIT_APPEND:
            if dispatcher is None:
                raise AppError(
                    ErrorCode.BAD_REQUEST,
                    f"写操作未启用：{request.operation}",
                )
            return dispatcher.dispatch(request.operation, request.payload_json)
        audit = request.audit
        if audit is None:
            raise AppError(ErrorCode.BAD_REQUEST, "缺少审计载荷")
        record = AuditRecord(
            ts=audit.ts,
            actor=audit.actor,
            role=audit.role,
            action=audit.action,
            target_type=audit.target_type,
            target_id=audit.target_id,
            result=audit.result,
            request_id=audit.request_id,
            detail_json=audit.detail_json,
        )
        record_id = audit_repository.append(record)
        return WriteAck(operation=request.operation, record_id=record_id)

    return app


def create_readonly_service_app(
    *,
    service_name: str,
    settings: Settings,
    platform: Platform,
    idgen: IdGen,
    port: int,
    readonly_service: ReadonlyDataService,
    collect: Callable[[], CheckReport],
) -> FastAPI:
    """创建只读服务应用（``rules`` / ``model`` / ``report``）。

    这些服务只挂载只读数据路由，不创建写队列、不持有写连接（D-03）。
    计算/导出能力见 ``capabilities``，未落地项明确返回 501 而不伪造结果。
    """
    app = _base_app(service_name, settings, f"{service_name} 服务")
    app.state.db_access = "readonly"
    registry = MetricsRegistry()
    app.add_middleware(RequestContextMiddleware, idgen=idgen, metrics=registry)
    register_exception_handlers(app)
    _install_loopback_guard(app)
    _mount_health(
        app,
        service_name=service_name,
        port=port,
        settings=settings,
        platform=platform,
        collect=collect,
    )
    app.include_router(create_readonly_data_router(readonly_service))

    @app.get("/internal/v1/service", summary="服务自述")
    def describe() -> dict[str, str]:
        return {
            "service": service_name,
            "db_access": "readonly",
            "capabilities": _capability_note(service_name),
        }

    @app.post("/internal/v1/compute", summary="计算能力（未落地时明确拒绝）")
    def compute() -> JSONResponse:
        payload = {
            "code": int(ErrorCode.UNAVAILABLE),
            "message": _capability_note(service_name),
            "data": None,
        }
        return JSONResponse(status_code=501, content=payload)

    return app


def _capability_note(service_name: str) -> str:
    """返回服务能力说明；未落地能力不伪造结果。"""
    notes = {
        "rules": "特征计算就绪；规则引擎待 C-08 闭环（ADR-0006 未决前置）",
        "model": "模型未部署；RUL 无 run-to-failure 数据时返回「不可估计」；不参与故障判定",
        "report": "报表导出仍由 nom-api 提供；服务化导出待 D-03 写转发改造",
    }
    return notes.get(service_name, "只读数据查询")
