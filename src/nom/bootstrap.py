"""装配根：唯一允许感知具体实现的文件（C-ARCH-02/05）。

平台实现、标识生成器、日志、配置读取与 Web 框架的装配都在此完成；
其余装配构建器与运维动作已下沉到 ``bootstrap_builders`` / ``bootstrap_ops``，
本模块保留公共 API re-export，避免调用方改动。
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, TypeVar

from nom.adapters.config_loader import ConfigError
from nom.adapters.config_loader import load_settings as load_settings_from_files
from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.logging_setup import setup_logging as setup_logging_impl
from nom.adapters.ntp_client import SntpTimeProbe
from nom.adapters.platform_linux import LinuxPlatform
from nom.adapters.platform_windows import WindowsPlatform
from nom.adapters.readonly_data_sqlite import SqliteReadonlyDataRepository
from nom.adapters.rng_system import SystemRng
from nom.api.app import create_app
from nom.application.causal_service import CausalService
from nom.application.config import Settings
from nom.application.readonly_data_service import ReadonlyDataService
from nom.bootstrap_builders import (
    build_assistant_service,
    build_cleaning_rules,
    build_data_catalog_probe,
    build_dataset_generation,
    build_dataset_publisher,
    build_dataset_writer,
    build_external_service,
    build_feature_service,
    build_fmea_service,
    build_kb_service,
    build_perf_service,
    build_quality_service,
    build_rtm_service,
    build_rul_service,
    build_rule_service,
    build_rules,
    resource_dir,
)
from nom.bootstrap_ops import (
    EXIT_FAILED,
    apply_migrations,
    guard_filesystem,
    initialize_users,
    resolve_listen_port,
    run_backup,
    run_restore,
)
from nom.ports.platform import Platform
from nom.self_check_runner import build_clock, collect_checks

__all__ = [
    "ConfigError",
    "EXIT_FAILED",
    "apply_migrations",
    "build_cleaning_rules",
    "build_data_catalog_probe",
    "build_dataset_generation",
    "build_dataset_publisher",
    "build_dataset_writer",
    "build_external_service",
    "build_feature_service",
    "build_fmea_service",
    "build_perf_service",
    "build_quality_service",
    "build_rule_service",
    "build_rules",
    "build_rtm_service",
    "build_rul_service",
    "collect_checks",
    "create_idgen",
    "create_platform",
    "guard_filesystem",
    "initialize_users",
    "load_data_classification_config",
    "load_settings",
    "resolve_listen_port",
    "resource_dir",
    "run_backup",
    "run_restore",
    "serve",
    "setup_logging",
]

_LOGGER = logging.getLogger("nom.bootstrap")


def create_platform() -> Platform:
    """按当前宿主选择平台适配器（本函数是唯一合法的平台分支点）。"""
    if sys.platform.startswith("win"):
        return WindowsPlatform()
    return LinuxPlatform()


def create_idgen() -> UuidIdGen:
    """返回标识生成器实现（业务代码不得直接使用 ``uuid``）。"""
    return UuidIdGen()


def load_settings(
    config_path: Path | None = None,
    cli_overrides: Mapping[str, Any] | None = None,
) -> Settings:
    """加载并校验配置（转调配置适配器，保持装配集中）。"""
    return load_settings_from_files(
        platform=create_platform(),
        config_path=config_path,
        cli_overrides=cli_overrides,
    )


def load_data_classification_config(
    path: Path | None = None,
) -> Any:
    """加载数据分类与存储规则（F-DATA-04）。"""
    from nom.adapters.data_classification_loader import load_data_classification

    resolved = path or (resource_dir() / "config" / "data-classification.yaml")
    return load_data_classification(resolved)


def setup_logging(
    settings: Settings, *, to_file: bool = True, filename: str = "nom.log"
) -> Path | None:
    """初始化日志；``--check`` 等只读模式必须传 ``to_file=False``。

    ``filename`` 用于服务化形态按服务隔离日志（ADR-0006 §4）。
    """
    return setup_logging_impl(settings, create_platform(), to_file=to_file, filename=filename)


_T = TypeVar("_T")


def _build_or_fail(component: str, builder: Callable[[], _T]) -> _T | None:
    """执行启动装配；失败时记录日志并返回 ``None``（调用方转 EXIT_FAILED）。"""
    try:
        return builder()
    except Exception as exc:  # noqa: BLE001 - 启动装配失败必须拒绝启动
        _LOGGER.exception("%s失败，拒绝启动：%s", component, exc)
        return None


def serve(
    settings: Settings,
    *,
    config_path: Path | None = None,
    service_name: str = "nom",
    migrate: bool = True,
    initialize: bool = True,
    service_mode: bool = False,
) -> int:
    """启动 HTTP 服务（C-ARCH-14/16/20、C-OBS-05）。

    ``service_name`` 用于日志文件隔离；``migrate`` / ``initialize`` 在
    ``nom-api`` 服务模式下必须为 ``False``——迁移与首启写入只能由
    ``nom-writer`` 承担（ADR-0006 §3/§4）。默认值保持单进程行为不变。
    """
    started = time.perf_counter()
    # 「关于」栏展示的本进程运行时间起点，须与 pages 路由使用同一单调时钟。
    process_started = time.monotonic()
    platform = create_platform()
    log_path = setup_logging(settings, to_file=True, filename=f"{service_name}.log")
    data_dir = settings.platform.data_dir or platform.data_dir()

    fs_error = guard_filesystem(settings, platform)
    if fs_error is not None:
        _LOGGER.error("拒绝启动：%s", fs_error)
        return EXIT_FAILED

    host = settings.app.listen_host
    port, port_note = resolve_listen_port(
        host,
        settings.app.listen_port,
        strict=settings.app.strict_port,
    )
    if port is None:
        _LOGGER.error("%s", port_note)
        return EXIT_FAILED
    if port_note is not None:
        _LOGGER.warning("%s", port_note)

    if migrate:
        try:
            apply_migrations(settings)
        except Exception as exc:  # noqa: BLE001 - 迁移失败必须拒绝启动
            _LOGGER.exception("数据库迁移失败，拒绝启动：%s", exc)
            return EXIT_FAILED

    # 首启用户初始化（F-SEC-01）
    idgen = create_idgen()
    time_probe = SntpTimeProbe()
    clock, time_check = build_clock(settings, time_probe)
    rng = SystemRng()

    warning_service = None
    warning_repo_ext = None
    service_ctx = None
    if service_mode:
        # 多服务模式（D-03）：api 只读打开数据库，业务写经回环转发到 nom-writer。
        from nom.services.api_context import build_api_service_context

        service_ctx = build_api_service_context(settings, clock=clock, idgen=idgen)
        auth_repo = service_ctx.auth_repository
        audit_service = service_ctx.audit_service
        audit_reader = service_ctx.audit_reader
        settings_service = service_ctx.settings_service
        warning_service = service_ctx.warning_service
        warning_repo_ext = service_ctx.warning_repo_ext
    elif initialize:
        try:
            from nom.adapters.auth_repository import AuthRepository

            auth_repo = AuthRepository(settings.data.db_path)
            initialize_users(settings, repository=auth_repo, rng=rng, idgen=idgen, clock=clock)
        except Exception as exc:  # noqa: BLE001 - 首启失败必须拒绝启动
            _LOGGER.exception("首启用户初始化失败，拒绝启动：%s", exc)
            return EXIT_FAILED
    else:
        from nom.adapters.auth_repository import AuthRepository

        auth_repo = AuthRepository(settings.data.db_path)

    data_catalog = _build_or_fail(
        "数据分类规则加载",
        lambda: (
            load_data_classification_config(),
            build_data_catalog_probe(settings, data_dir=data_dir),
        ),
    )
    if data_catalog is None:
        return EXIT_FAILED

    rules = _build_or_fail("预警规则加载", lambda: build_rules(settings, data_dir=data_dir))
    if rules is None:
        return EXIT_FAILED

    cleaning_rules = _build_or_fail(
        "清洗规则加载", lambda: build_cleaning_rules(settings, data_dir=data_dir)
    )
    if cleaning_rules is None:
        return EXIT_FAILED

    # 质量门自检服务（F-EQ-03、GB/T 46129—2025 6.1.3.1）
    quality_service = _build_or_fail(
        "质量服务装配",
        lambda: build_quality_service(
            settings=settings,
            cleaning_rules=cleaning_rules,
            data_dir=data_dir,
            clock=clock,
            idgen=idgen,
        ),
    )
    if quality_service is None:
        return EXIT_FAILED

    # 规则注册表服务（F-SYS-01、GB/T 46129 6.1.3.3、7.3.7）
    rule_service = _build_or_fail(
        "规则注册表加载", lambda: build_rule_service(settings, data_dir=data_dir)
    )
    if rule_service is None:
        return EXIT_FAILED

    # 故障原因推理服务（F-DET-01、GB/T 46129 6.3.4/7.3.1）
    causal_service = _build_or_fail("因果推理服务装配", lambda: CausalService(clock=clock))
    if causal_service is None:
        return EXIT_FAILED

    # 特征计算服务（F-FEAT-01、GB/T 46129—2025 6.1.3.2/6.2.4/7.3.2/3）
    try:
        feature_service = build_feature_service(settings, data_dir=data_dir)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.exception("特征服务装配失败，拒绝启动：%s", exc)
        return EXIT_FAILED

    # RUL 不确定度量化服务（F-RUL-01、GB/T 46129—2025 6.4.4）
    try:
        rul_service = build_rul_service(settings, data_dir=data_dir, clock=clock)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.exception("RUL 服务装配失败，拒绝启动：%s", exc)
        return EXIT_FAILED

    # 性能基准与容量实测服务（F-SYS-13、GB/T 46129—2025 7.4.2.7/9.1.3）
    perf_service = _build_or_fail(
        "性能服务装配",
        lambda: build_perf_service(
            settings, data_dir=data_dir, clock=clock, process_started=process_started
        ),
    )
    if perf_service is None:
        return EXIT_FAILED

    # RTM 与验收证据包服务（F-SYS-12、GB/T 46129—2025 9.1.1）
    rtm_service = _build_or_fail(
        "RTM 服务装配",
        lambda: build_rtm_service(settings, data_dir=data_dir, clock=clock, platform=platform),
    )
    if rtm_service is None:
        return EXIT_FAILED

    # FMEA 库与感知终端配置（F-FMEA-01、GB/T 46129 6.1.1.1）
    try:
        fmea_service = build_fmea_service(resource_dir())
    except Exception as exc:  # noqa: BLE001
        _LOGGER.exception("FMEA 配置加载失败，拒绝启动：%s", exc)
        return EXIT_FAILED

    # 外部只读数据源服务（F-DATA-05、ADR-0010）
    external_service = build_external_service(
        settings=settings, clock=clock, idgen=idgen, data_dir=data_dir
    )

    # 运维数据服务（F-DATA-06、GB/T 46129 6.2.3）
    from nom.application.operations_service import OperationsService

    if service_ctx is not None:
        # 多服务模式：只读查询，写入由 writer 承接（运维写转发为 D-03 剩余项）。
        ops_service = service_ctx.ops_service
    else:
        from nom.adapters.operations_sqlite import SqliteOperationsRepository

        ops_repo = SqliteOperationsRepository(settings.data.db_path)
        ops_service = OperationsService(ops_repo, idgen=idgen, clock=clock)

    local_writes = None
    if not service_mode:
        from nom.bootstrap_local import build_local_write_services

        local_writes = build_local_write_services(settings, config_path=config_path, clock=clock)
        audit_service = local_writes.audit_service
        audit_reader = local_writes.audit_reader
        settings_service = local_writes.settings_service

    kb_service = build_kb_service(settings, service_mode=service_mode)
    # AI 运维助手（F-KB-02、ADR-0021）：默认离线，模板降级。
    assistant_service = build_assistant_service(settings, clock=clock, audit=audit_service)
    # 只读实时/准实时数据服务（F-DATA-02、ADR-0016）
    readonly_service = ReadonlyDataService(
        SqliteReadonlyDataRepository(settings.data.db_path, settings.data.ts_dir)
    )

    app = create_app(
        settings=settings,
        platform=platform,
        idgen=idgen,
        clock=clock,
        rng=rng,
        auth_repository=auth_repo,
        audit=audit_service,
        audit_reader=audit_reader,
        settings_service=settings_service,
        collect=lambda: collect_checks(
            settings_service.current(), platform=platform, time_check=time_check
        ),
        data_catalog=data_catalog,
        fmea_service=fmea_service,
        external_service=external_service,
        operations_service=ops_service,
        quality_service=quality_service,
        rule_service=rule_service,
        feature_service=feature_service,
        causal_service=causal_service,
        rul_service=rul_service,
        perf_service=perf_service,
        rtm_service=rtm_service,
        readonly_service=readonly_service,
        warning_service=warning_service,
        warning_repo_ext=warning_repo_ext,
        kb_service=kb_service,
        assistant_service=assistant_service,
        process_started=process_started,
        service_name=service_name,
        service_mode=service_mode,
    )
    app.state.cleaning_rules = cleaning_rules
    app.state.rules = rules

    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
    _LOGGER.info(
        "启动摘要：version=%s platform=%s arch=%s data_dir=%s models=%s listen=%s log=%s stage_ms=%s",
        settings.app.version,
        platform.os_tag(),
        platform.arch(),
        data_dir,
        "未部署",
        f"{host}:{port}",
        log_path or "stdout",
        elapsed_ms,
    )

    import uvicorn  # 延迟导入，--check 不加载服务器

    try:
        uvicorn.run(app, host=host, port=port, log_config=None, access_log=False)
    finally:
        if local_writes is not None:
            local_writes.audit_queue.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    """``python -m nom`` 的入口（转调 CLI）。"""
    from nom.cli import main as cli_main

    return cli_main(argv)
