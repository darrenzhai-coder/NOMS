"""服务运行时装配与启动（D-02、ADR-0006 §4/§5）。

- 每个服务独立进程、独立端口、独立日志、独立失败隔离。
- ``nom-writer`` 先启并负责迁移；其余服务只读打开数据库，不迁移、不建库。
- 服务模式强制严格端口（C-ARCH-20），端口被占拒绝启动。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from nom.adapters.ntp_client import SntpTimeProbe
from nom.adapters.readonly_data_sqlite import SqliteReadonlyDataRepository
from nom.adapters.write_queue import SqliteWriteQueue
from nom.application.config import Settings
from nom.application.readonly_data_service import ReadonlyDataService
from nom.application.self_check import CheckItem, CheckReport, summarize
from nom.bootstrap_ops import (
    EXIT_FAILED,
    apply_migrations,
    guard_filesystem,
    resolve_listen_port,
)
from nom.self_check_runner import build_clock, collect_checks
from nom.services.apps import create_readonly_service_app, create_writer_service_app
from nom.services.registry import ServiceSpec, get_spec, is_loopback_host, resolve_port

__all__ = [
    "ServiceRuntime",
    "ServiceStartupError",
    "build_runtime",
    "check_service",
    "resolve_service_paths",
    "run_service",
]

EXIT_OK = 0

_LOGGER = logging.getLogger("nom.services.runner")

_LOOPBACK = "127.0.0.1"


class ServiceStartupError(RuntimeError):
    """服务装配前置条件不满足（调用方转为退出码，不抛堆栈）。"""


@dataclass(slots=True)
class ServiceRuntime:
    """已装配的服务运行时（持有需显式关闭的资源）。"""

    name: str
    app: object
    queue: SqliteWriteQueue | None = None

    def close(self) -> None:
        """释放写队列等资源。"""
        if self.queue is not None:
            self.queue.close()
            self.queue = None


def resolve_service_paths(settings: Settings, data_dir: Path) -> tuple[Path, Path]:
    """返回 ``(db_path, ts_dir)`` 的绝对路径（相对路径以数据目录为基准）。"""
    db_path = settings.data.db_path
    if not db_path.is_absolute():
        db_path = data_dir / db_path
    ts_dir = settings.data.ts_dir
    if not ts_dir.is_absolute():
        ts_dir = data_dir / ts_dir
    return db_path, ts_dir


def _collector(settings: Settings, platform, time_check) -> object:
    """构造与 ``nom --check`` 共用的只读探测闭包。"""

    def _run() -> CheckReport:
        return collect_checks(settings, platform=platform, time_check=time_check)

    return _run


def _apply_service_overrides(
    settings: Settings,
    *,
    spec: ServiceSpec,
    host: str | None,
    port: int | None,
) -> Settings:
    """应用服务模式的端口/主机覆盖；强制严格端口与回环约束。"""
    resolved_host = host or _LOOPBACK
    if spec.loopback_only and not is_loopback_host(resolved_host):
        raise ServiceStartupError(
            f"{spec.name} 服务仅允许回环监听，拒绝 host={resolved_host}（ADR-0006 §4）"
        )
    return settings.with_app(
        listen_host=resolved_host,
        listen_port=resolve_port(spec.name, port),
        strict_port=True,
    )


def build_runtime(
    name: str, settings: Settings, *, config_path: Path | None = None
) -> ServiceRuntime:
    """装配非 api 服务的应用（``writer`` / ``rules`` / ``model`` / ``report``）。"""
    from nom.adapters.audit_sqlite import SqliteAuditRepository
    from nom.bootstrap import create_idgen, create_platform
    from nom.services.write_handlers import WriterDispatcher

    spec = get_spec(name)
    if spec.name == "api":
        raise ServiceStartupError("nom-api 复用单进程装配，请通过 run_service 启动")

    platform = create_platform()
    data_dir = settings.platform.data_dir or platform.data_dir()
    db_path, ts_dir = resolve_service_paths(settings, data_dir)
    clock, time_check = build_clock(settings, SntpTimeProbe())
    collect = _collector(settings, platform, time_check)
    idgen = create_idgen()

    queue: SqliteWriteQueue | None = None
    if spec.writable:
        # 唯一写者：迁移与建库只在此服务发生。
        apply_migrations(settings)
        queue = SqliteWriteQueue(
            db_path,
            max_size=settings.concurrency.write_queue_max,
            timeout_ms=settings.concurrency.write_queue_timeout_ms,
        )
        audit_repository = SqliteAuditRepository(db_path, submit=queue.submit)
        dispatcher = WriterDispatcher(
            db_path=db_path,
            audit_repository=audit_repository,
            settings=settings,
            clock=clock,
            config_path=config_path,
        )
        app = create_writer_service_app(
            settings=settings,
            platform=platform,
            idgen=idgen,
            audit_repository=audit_repository,
            port=settings.app.listen_port,
            collect=collect,
            dispatcher=dispatcher,
        )
        return ServiceRuntime(name=spec.name, app=app, queue=queue)

    if not db_path.is_file():
        raise ServiceStartupError(
            f"数据库不存在：{db_path}；请先启动 nom-writer 完成初始化（ADR-0006 §4）"
        )
    readonly_repo = SqliteReadonlyDataRepository(db_path, ts_dir)
    app = create_readonly_service_app(
        service_name=spec.name,
        settings=settings,
        platform=platform,
        idgen=idgen,
        port=settings.app.listen_port,
        readonly_service=ReadonlyDataService(readonly_repo),
        collect=collect,
    )
    return ServiceRuntime(name=spec.name, app=app)


def _serve_api(settings: Settings, *, config_path: Path | None) -> int:
    """``nom-api`` 以只读 + 写转发装配，不迁移、不首启写入（D-03）。"""
    from nom.bootstrap import serve

    return serve(
        settings,
        config_path=config_path,
        service_name="nom-api",
        migrate=False,
        initialize=False,
        service_mode=True,
    )


def _run_uvicorn(app: object, host: str, port: int) -> int:
    """启动单个服务的 ASGI 服务器（单进程，无 reload）。"""
    import uvicorn

    try:
        uvicorn.run(app, host=host, port=port, log_config=None, access_log=False)
    except OSError as exc:  # 端口被占或绑定失败：隔离在本服务，不影响其他服务
        _LOGGER.error("服务监听失败（%s:%s）：%s", host, port, exc)
        return EXIT_FAILED
    return EXIT_OK


def run_service(
    name: str,
    settings: Settings,
    *,
    config_path: Path | None = None,
    host: str | None = None,
    port: int | None = None,
) -> int:
    """启动指定服务；失败只影响本进程，返回非 0 退出码。"""
    try:
        spec = get_spec(name)
        effective = _apply_service_overrides(settings, spec=spec, host=host, port=port)
    except ServiceStartupError as exc:
        _LOGGER.error("拒绝启动：%s", exc)
        return EXIT_FAILED

    from nom.bootstrap import create_platform, setup_logging

    platform = create_platform()
    log_path = setup_logging(effective, to_file=True, filename=f"nom-{spec.name}.log")
    data_dir = effective.platform.data_dir or platform.data_dir()

    fs_error = guard_filesystem(effective, platform)
    if fs_error is not None:
        _LOGGER.error("拒绝启动：%s", fs_error)
        return EXIT_FAILED

    resolved, note = resolve_listen_port(
        effective.app.listen_host, effective.app.listen_port, strict=True
    )
    if resolved is None:
        _LOGGER.error("%s", note)
        return EXIT_FAILED
    effective = effective.with_app(listen_port=resolved)

    _LOGGER.info(
        "服务启动：name=%s listen=%s:%s data_dir=%s log=%s",
        spec.name,
        effective.app.listen_host,
        resolved,
        data_dir,
        log_path or "stdout",
    )

    if spec.name == "api":
        return _serve_api(effective, config_path=config_path)

    try:
        runtime = build_runtime(spec.name, effective, config_path=config_path)
    except ServiceStartupError as exc:
        _LOGGER.error("服务装配失败：%s", exc)
        return EXIT_FAILED
    except Exception as exc:  # noqa: BLE001 - 启动失败必须受控退出
        _LOGGER.exception("服务装配异常：%s", exc)
        return EXIT_FAILED

    try:
        return _run_uvicorn(runtime.app, effective.app.listen_host, resolved)
    finally:
        runtime.close()


def check_service(
    name: str,
    settings: Settings,
    *,
    host: str | None = None,
    port: int | None = None,
) -> int:
    """服务模式只读自检（不迁移、不建库、不写文件）。"""
    from nom.bootstrap import create_platform

    try:
        spec = get_spec(name)
        effective = _apply_service_overrides(settings, spec=spec, host=host, port=port)
    except ServiceStartupError as exc:
        _LOGGER.error("自检失败：%s", exc)
        return EXIT_FAILED

    platform = create_platform()
    data_dir = effective.platform.data_dir or platform.data_dir()
    db_path, _ts_dir = resolve_service_paths(effective, data_dir)
    report = collect_checks(effective, platform=platform, include_port=True)
    items = list(report.items)
    if not spec.writable:
        items.append(
            CheckItem(
                "db_available",
                db_path.is_file(),
                f"{db_path}（只读服务依赖 nom-writer 初始化）",
            )
        )
    report = summarize(items)
    for item in report.items:
        level = logging.INFO if item.ok else logging.ERROR
        _LOGGER.log(level, "[%s] %s: %s", "OK" if item.ok else "FAIL", item.name, item.detail)
    _LOGGER.info("服务自检（%s）：%s", spec.name, "通过" if report.ok else "未通过")
    return EXIT_OK if report.ok else EXIT_FAILED
