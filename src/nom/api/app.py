"""FastAPI 应用工厂（C-OBS-03、C-API-01/02）。

只依赖端口与 application 层，不直接引用任何适配器实现；
平台/标识生成器等具体实现由 ``nom.bootstrap`` 注入。
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from nom.adapters.warning_repository_ext import WarningRepositoryExt
from nom.api.errors_handlers import register_exception_handlers
from nom.api.middleware import RequestContextMiddleware
from nom.api.routes.assistant import create_assistant_router
from nom.api.routes.audit import create_audit_router
from nom.api.routes.auth import create_auth_router
from nom.api.routes.capacity import create_capacity_router
from nom.api.routes.compress import create_compress_router
from nom.api.routes.data_catalog import create_data_catalog_router
from nom.api.routes.data_stub import create_data_router
from nom.api.routes.external import create_external_router
from nom.api.routes.features import create_features_router, inject_feature_service
from nom.api.routes.fmea import create_fmea_router
from nom.api.routes.harmony_contract import register_harmony_routes
from nom.api.routes.health import create_health_router, create_service_health_router
from nom.api.routes.links import create_links_router
from nom.api.routes.pages import create_pages_router
from nom.api.routes.perf import create_perf_router, inject_perf_service
from nom.api.routes.quality import create_quality_router, inject_quality_service
from nom.api.routes.readonly_data import create_readonly_data_router
from nom.api.routes.rul import create_rul_router, inject_rul_service
from nom.api.routes.rules import create_rules_router
from nom.api.routes.settings import create_settings_router
from nom.api.routes.users import create_users_router
from nom.api.routes.warnings import create_warnings_router
from nom.api.security import RbacMiddleware
from nom.application.assistant_service import AssistantService
from nom.application.audit_service import AuditService
from nom.application.capacity_service import CapacityService
from nom.application.causal_service import CausalService
from nom.application.config import Settings
from nom.application.external_service import ExternalService
from nom.application.feature_service import FeatureService
from nom.application.fmea_service import FmeaService
from nom.application.metrics import MetricsRegistry
from nom.application.operations_service import OperationsService
from nom.application.perf_service import PerfService
from nom.application.quality_service import QualityService
from nom.application.readonly_data_service import ReadonlyDataService
from nom.application.rtm_service import RtmService
from nom.application.rul_service import RulService
from nom.application.rule_service import RuleService
from nom.application.self_check import CheckReport
from nom.application.settings_service import SettingsService
from nom.application.user_service import UserService
from nom.application.warning_service import WarningService
from nom.domain.data_classification import DataClassificationCatalog
from nom.ports.audit import AuditQueryReader
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock
from nom.ports.data_catalog import DataCatalogProbe
from nom.ports.idgen import IdGen
from nom.ports.platform import Platform
from nom.ports.rng import Rng

__all__ = ["create_app"]

_LOGGER = logging.getLogger("nom.api.app")


def _resource_root() -> Path:
    """资源根目录：打包态为 PyInstaller 解包目录，开发态为仓库根。

    onedir 产物把 ``templates/``、``static/`` 放进 ``_internal``，由
    ``sys._MEIPASS`` 指向；按源码相对路径推导会落到系统临时目录，导致页面 404。
    """
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parents[3]


def _source_root() -> Path:
    """源码根（``src/nom``）：打包态取自随包副本，开发态取自源码树。

    ``/api/links/*`` 需读取 ``pages/__init__.py`` 与 ``api/routes/pages.py``
    做静态一致性校验；这两份源码文件由 ``package.py`` 随包（R-M4-PKG-02）。
    """
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root) / "src" / "nom"
    return Path(__file__).resolve().parents[1]


def _register_warning_routes(
    app: FastAPI,
    *,
    settings: Settings,
    clock: Clock | None,
    audit: AuditService | None,
    warning_service: WarningService | None,
    warning_repo_ext: WarningRepositoryExt | None,
    service_mode: bool,
) -> None:
    """注册预警路由；单进程模式允许本地仓储兜底，多服务模式必须注入。"""
    if warning_service is not None and warning_repo_ext is not None:
        app.include_router(
            create_warnings_router(
                warning_service=warning_service,
                repo_ext=warning_repo_ext,
                clock=clock,
                audit=audit,
            ),
            prefix="/api",
        )
        return
    if clock is None or service_mode:
        return

    from nom.adapters.warning_sqlite import SqliteWarningRepository

    db_path = settings.platform.data_dir / "nom.db"
    repo_ext = WarningRepositoryExt(db_path=db_path, clock=clock)
    warning_repo = SqliteWarningRepository(_db_path=db_path, _clock=clock)
    local_warning_service = WarningService(_repo=warning_repo, _clock=clock)
    app.include_router(
        create_warnings_router(
            warning_service=local_warning_service,
            repo_ext=repo_ext,
            clock=clock,
            audit=audit,
        ),
        prefix="/api",
    )


def _register_operations_routes(
    app: FastAPI,
    *,
    settings: Settings,
    clock: Clock | None,
    idgen: IdGen,
    operations_service: OperationsService | None,
    service_mode: bool,
) -> None:
    """注册运维数据路由；单进程模式允许本地仓储兜底，多服务模式必须注入。"""
    if operations_service is None and clock is not None and not service_mode:
        from nom.adapters.operations_sqlite import SqliteOperationsRepository

        repo = SqliteOperationsRepository(settings.data.db_path)
        operations_service = OperationsService(repo, idgen=idgen, clock=clock)

    if operations_service is None:
        return

    from nom.api.routes.operations import create_operations_router

    app.include_router(create_operations_router(operations_service), prefix="/api")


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
    fmea_service: FmeaService | None = None,
    external_service: ExternalService | None = None,
    operations_service: OperationsService | None = None,
    quality_service: QualityService | None = None,
    rule_service: RuleService | None = None,
    feature_service: FeatureService | None = None,
    causal_service: CausalService | None = None,
    rul_service: RulService | None = None,
    perf_service: PerfService | None = None,
    rtm_service: RtmService | None = None,
    capacity_service: CapacityService | None = None,
    readonly_service: ReadonlyDataService | None = None,
    audit: AuditService | None = None,
    audit_reader: AuditQueryReader | None = None,
    settings_service: SettingsService | None = None,
    warning_service: WarningService | None = None,
    warning_repo_ext: WarningRepositoryExt | None = None,
    kb_service=None,
    assistant_service: AssistantService | None = None,
    process_started: float | None = None,
    service_name: str = "nom",
    service_mode: bool = False,
) -> FastAPI:
    """组装 API 应用。

    ``collect`` 必须来自与 ``--check`` 相同的自检实现（C-OBS-07）。
    ``clock``/``rng``/``auth_repository`` 三者齐备时挂载认证路由；
    由 ``bootstrap.serve`` 注入，未传入时不挂载（保持 health/pages 测试最小侵入）。
    ``data_catalog`` 为分类规则目录与核验端口的组合，未传入时不挂载
    ``/api/data-catalog``（保持既有测试最小侵入）。
    ``quality_service`` 为质量门自检服务，未传入时不挂载 ``/api/quality/*``。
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
    app.state.kb_service = kb_service
    app.state.assistant_service = assistant_service
    # 多服务模式（D-03）：本进程不得持有可写连接，写请求经回环转发到 nom-writer。
    app.state.db_access = "readonly" if service_mode else "readwrite"

    # RBAC 中间件先添加（内层），RequestContextMiddleware 后添加（外层），
    # 使越权响应仍带 request_id（C-OBS-01）。未注入认证依赖时不启用，
    # 保持只读/最小化测试应用的既有行为。
    if auth_repository is not None and clock is not None and settings.auth.enabled:
        app.add_middleware(
            RbacMiddleware,
            settings=settings,
            repository=auth_repository,
            clock=clock,
            audit=audit,
        )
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
    # 服务化形态的统一探针端点（D-02、ADR-0006）：与 /api/health 共用同一 collector。
    app.include_router(
        create_service_health_router(
            service_name=service_name,
            port=settings.app.listen_port,
            settings=settings,
            collect=collector,
        )
    )

    # 页面路由（Jinja2 服务端渲染）
    resource_root = _resource_root()
    templates_dir = resource_root / "templates"
    static_dir = resource_root / "static"
    pages_router, templates = create_pages_router(
        templates_dir=templates_dir,
        static_dir=static_dir,
        settings=settings,
        clock=clock,
        auth_repository=auth_repository,
        process_started=process_started,
    )

    app.include_router(pages_router)

    # AI 运维助手（F-KB-02、ADR-0021）：只读问答，默认模板降级。
    if assistant_service is not None:
        app.include_router(create_assistant_router(assistant_service))

    # 导航死链校验路由（F-DASH-01）
    templates_dir = resource_root / "templates"
    source_root = _source_root()
    pages_init = source_root / "pages" / "__init__.py"
    pages_routes = source_root / "api" / "routes" / "pages.py"
    app.include_router(
        create_links_router(
            templates_dir=templates_dir,
            pages_init=pages_init,
            pages_routes=pages_routes,
        )
    )

    # 业务数据 stub 路由（演示仿真数据；自检明细与 --check 共用 collector）
    app.include_router(
        create_data_router(
            settings=settings,
            platform=platform,
            collect=collector,
            audit=audit,
            clock=clock,
        )
    )

    # 只读实时/准实时数据服务（F-DATA-02、ADR-0016）：只注册 GET/HEAD。
    if readonly_service is not None:
        app.include_router(create_readonly_data_router(readonly_service))

    # 数据分类与存储规则目录（F-DATA-04）：规则与探测端口由 bootstrap 注入。
    if data_catalog is not None:
        catalog, probe = data_catalog
        app.include_router(create_data_catalog_router(catalog=catalog, probe=probe))

    # 预警汇总/分类/评估/反馈（F-WARN-02）：由 bootstrap 注入服务与仓储扩展。
    # 多服务模式下必须注入转发/只读实现，禁止在 api 进程内构造写仓储（D-03）。
    _register_warning_routes(
        app,
        settings=settings,
        clock=clock,
        audit=audit,
        warning_service=warning_service,
        warning_repo_ext=warning_repo_ext,
        service_mode=service_mode,
    )

    # FMEA 库与感知终端配置（F-FMEA-01、GB/T 46129 6.1.1.1）：只读路由。
    if fmea_service is not None:
        app.include_router(create_fmea_router(fmea_service))

    # 外部只读数据源管理（F-DATA-05、ADR-0010）：由 bootstrap 注入。
    if external_service is not None:
        app.include_router(create_external_router(service=external_service))

    # 认证路由：clock/rng/repository 三者齐备才挂载（由 bootstrap.serve 注入）。
    if clock is not None and rng is not None and auth_repository is not None:
        app.include_router(
            create_auth_router(
                settings=settings,
                clock=clock,
                rng=rng,
                repository=auth_repository,
                audit=audit,
            ),
            prefix="/api",
        )

    # 用户生命周期管理（G04、F-SYS-08）：仅管理员，路由级 RBAC 已映射 USER_MANAGE。
    if clock is not None and rng is not None and idgen is not None and auth_repository is not None:
        user_service = UserService(
            repository=auth_repository,
            rng=rng,
            clock=clock,
            idgen=idgen,
            audit=audit,
        )
        app.include_router(
            create_users_router(settings=settings, service=user_service),
            prefix="/api",
        )

    # 审计查询与导出（G06、F-SYS-09）：查询只读，导出写审计。
    if audit_reader is not None:
        app.include_router(
            create_audit_router(settings=settings, reader=audit_reader, audit=audit),
            prefix="/api",
        )

    # 平台配置读写（G17、F-SYS-01）：由 bootstrap 注入 SettingsService。
    if settings_service is not None:
        app.include_router(
            create_settings_router(
                settings=settings,
                service=settings_service,
                audit=audit,
            ),
            prefix="/api",
        )

    # 运维数据路由（F-DATA-06）：由 bootstrap 注入服务；未传入时不挂载。
    # 多服务模式下不在此构造写仓储，避免 api 进程持有可写连接（D-03）。
    _register_operations_routes(
        app,
        settings=settings,
        clock=clock,
        idgen=idgen,
        operations_service=operations_service,
        service_mode=service_mode,
    )

    # 压缩统计路由（F-DATA-07）：始终挂载，未注入压缩器时返回 501。
    app.include_router(create_compress_router())

    # 质量门路由（F-EQ-03）：由 bootstrap 注入服务。
    if quality_service is not None:
        inject_quality_service(quality_service)
        app.include_router(create_quality_router())

    # 规则注册表路由（F-SYS-01）：由 bootstrap 注入服务。
    if rule_service is not None:
        app.include_router(create_rules_router(rule_service), prefix="/api")

    # 特征计算路由（F-FEAT-01）：由 bootstrap 注入服务。
    if feature_service is not None:
        inject_feature_service(feature_service)
        app.include_router(create_features_router(clock=clock))

    # 故障原因推理路由（F-DET-01）：由 bootstrap 注入服务。
    if causal_service is not None:
        from nom.api.routes.causal import create_causal_router, inject_causal_service

        inject_causal_service(causal_service)
        app.include_router(create_causal_router(clock=clock))

    # RUL 不确定度量化路由（F-RUL-01）：由 bootstrap 注入服务。
    if rul_service is not None:
        inject_rul_service(rul_service)
        app.include_router(create_rul_router())

    # 性能基准与容量实测路由（F-SYS-13）：由 bootstrap 注入服务。
    if perf_service is not None:
        inject_perf_service(perf_service)
    app.include_router(create_perf_router())

    # 容量规格与 OSA-CBM 映射路由（F-SYS-11、GB/T 46129 7.4.1.1）：由 bootstrap 注入服务。
    app.include_router(create_capacity_router())

    # RTM 与验收证据包路由（F-SYS-12、GB/T 46129—2025 9.1.1）：由 bootstrap 注入服务。
    if rtm_service is not None:
        from nom.api.routes.rtm import create_rtm_router, inject_rtm_service

        inject_rtm_service(rtm_service)
        app.include_router(create_rtm_router())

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
    register_harmony_routes(app, clock=clock, idgen=idgen, settings_service=settings_service)

    return app
