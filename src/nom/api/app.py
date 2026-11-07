"""FastAPI 应用工厂（C-OBS-03、C-API-01/02）。

只依赖端口与 application 层，不直接引用任何适配器实现；
平台/标识生成器等具体实现由 ``nom.bootstrap`` 注入。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from nom.api.errors_handlers import register_exception_handlers
from nom.api.middleware import RequestContextMiddleware
from nom.api.routes.auth import create_auth_router
from nom.api.routes.data_catalog import create_data_catalog_router
from nom.api.routes.data_stub import create_data_router
from nom.api.routes.health import create_health_router
from nom.api.routes.pages import create_pages_router
from nom.application.config import Settings
from nom.application.metrics import MetricsRegistry
from nom.application.self_check import CheckReport
from nom.domain.data_classification import DataClassificationCatalog
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock
from nom.ports.data_catalog import DataCatalogProbe
from nom.ports.idgen import IdGen
from nom.ports.platform import Platform
from nom.ports.rng import Rng

__all__ = ["create_app"]

_LOGGER = logging.getLogger("nom.api.app")


def create_app(
    *,
    settings: Settings,
    platform: Platform,
    idgen: IdGen,
    clock: Clock | None = None,
    rng: Rng | None = None,
    auth_repository: UserRepository | None = None,
    metrics: MetricsRegistry | None = None,
    collect: Callable[[], CheckReport] | None = None,
    data_catalog: tuple[DataClassificationCatalog, DataCatalogProbe] | None = None,
    process_started: float | None = None,
) -> FastAPI:
    """组装 API 应用。

    ``collect`` 必须来自与 ``--check`` 相同的自检实现（C-OBS-07）。
    ``clock``/``rng``/``auth_repository`` 三者齐备时挂载认证路由；
    由 ``bootstrap.serve`` 注入，未传入时不挂载（保持 health/pages 测试最小侵入）。
    ``data_catalog`` 为分类规则目录与核验端口的组合，未传入时不挂载
    ``/api/data-catalog``（保持既有测试最小侵入）。
    """
    registry = metrics or MetricsRegistry()
    registry.set_gauge(
        "nom_app_info",
        1,
        labels={"version": settings.app.version},
        help_text="当前运行版本（值恒为 1）",
    )

    app = FastAPI(
        title=f"{settings.app.name} API",
        version=settings.app.version,
        description="核电智能运维平台接口。所有接口只提供辅助决策，不生成生产控制指令。",
    )
    app.state.settings = settings
    app.state.platform = platform
    app.state.metrics = registry

    app.add_middleware(RequestContextMiddleware, idgen=idgen, metrics=registry)
    register_exception_handlers(app)

    collector = collect or (lambda: CheckReport(items=()))
    app.include_router(
        create_health_router(
            settings=settings,
            platform=platform,
            collect=collector,
            probe_token=settings.app.probe_token,
        )
    )

    # 页面路由（Jinja2 服务端渲染）
    templates_dir = Path(__file__).resolve().parents[3] / "templates"
    static_dir = Path(__file__).resolve().parents[3] / "static"
    pages_router, templates = create_pages_router(
        templates_dir=templates_dir,
        static_dir=static_dir,
        settings=settings,
        clock=clock,
        auth_repository=auth_repository,
        process_started=process_started,
    )

    app.include_router(pages_router)

    # 业务数据 stub 路由（演示仿真数据；自检明细与 --check 共用 collector）
    app.include_router(
        create_data_router(
            settings=settings,
            platform=platform,
            collect=collector,
        )
    )

    # 数据分类与存储规则目录（F-DATA-04）：规则与探测端口由 bootstrap 注入。
    if data_catalog is not None:
        catalog, probe = data_catalog
        app.include_router(create_data_catalog_router(catalog=catalog, probe=probe))

    # 认证路由：clock/rng/repository 三者齐备才挂载（由 bootstrap.serve 注入）。
    if clock is not None and rng is not None and auth_repository is not None:
        app.include_router(
            create_auth_router(
                settings=settings,
                clock=clock,
                rng=rng,
                repository=auth_repository,
            ),
            prefix="/api",
        )

    @app.get(
        "/metrics",
        response_class=PlainTextResponse,
        include_in_schema=False,
        summary="Prometheus 指标",
    )
    async def metrics_endpoint() -> PlainTextResponse:
        """输出 Prometheus 文本格式指标（C-OBS-03）。"""
        return PlainTextResponse(registry.render(), media_type="text/plain; version=0.0.4")

    _LOGGER.debug("API 已装配：version=%s", settings.app.version)
    return app
