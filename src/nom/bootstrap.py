"""装配根：唯一允许感知具体实现的文件（C-ARCH-02/05）。

平台实现、标识生成器、日志、配置读取与 Web 框架的装配都在此完成；
其他层只依赖端口协议与 application 层。
"""

from __future__ import annotations

import logging
import sqlite3
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from nom.adapters.clock_system import SystemClock
from nom.adapters.config_loader import ConfigError
from nom.adapters.config_loader import load_settings as load_settings_from_files
from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.logging_setup import setup_logging as setup_logging_impl
from nom.adapters.platform_linux import LinuxPlatform
from nom.adapters.platform_windows import WindowsPlatform
from nom.adapters.probes import (
    check_case_sensitivity,
    check_db,
    check_disk_space,
    check_glibc,
    check_locale,
    check_network_fs,
    check_port,
    check_writable,
    find_free_port,
)
from nom.adapters.rng_system import SystemRng
from nom.api.app import create_app
from nom.application.config import Settings
from nom.application.self_check import CheckItem, CheckReport, summarize
from nom.db.backup import create_backup
from nom.db.schema import current_revision, expected_head, is_known_revision, upgrade_to_head
from nom.domain.data_classification import DataClassificationCatalog
from nom.domain.dataset import GeneratedDataset
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock
from nom.ports.data_catalog import DataCatalogProbe
from nom.ports.dataset_publisher import DatasetPublisher
from nom.ports.dataset_writer import DatasetWriter
from nom.ports.idgen import IdGen
from nom.ports.platform import Platform
from nom.ports.rng import Rng

__all__ = [
    "ConfigError",
    "apply_migrations",
    "build_dataset_generation",
    "build_dataset_publisher",
    "build_dataset_writer",
    "build_data_catalog_probe",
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
    "serve",
    "setup_logging",
]

EXIT_FAILED = 1

# 桌面模式端口漂移的最大尝试次数（C-ARCH-20）
PORT_DRIFT_ATTEMPTS = 20

_LOGGER = logging.getLogger("nom.bootstrap")


def create_platform() -> Platform:
    """按当前宿主选择平台适配器（本函数是唯一合法的平台分支点）。"""
    if sys.platform.startswith("win"):
        return WindowsPlatform()
    return LinuxPlatform()


def create_idgen() -> IdGen:
    """返回标识生成器实现（业务代码不得直接使用 ``uuid``）。"""
    return UuidIdGen()


def build_dataset_writer(schema_version: str = "1.0.0") -> DatasetWriter:
    """装配数据集写入器（F-DATA-03）。

    延迟导入 pyarrow 实现，避免 ``--check`` 等只读路径加载重型依赖。
    """
    from nom.adapters.parquet_dataset_writer import ParquetDatasetWriter

    return ParquetDatasetWriter(schema_version=schema_version)


def build_dataset_generation() -> Callable[..., GeneratedDataset]:
    """返回数据集生成函数（application 层纯内存实现）。"""
    from nom.application.dataset_generation import generate_dataset

    return generate_dataset


def build_dataset_publisher() -> DatasetPublisher:
    """装配数据集发布器（D-08、ADR-0007 §6）。

    延迟导入 pyarrow 实现，避免只读路径加载重型依赖。
    """
    from nom.adapters.dataset_publisher import FilesystemDatasetPublisher

    return FilesystemDatasetPublisher()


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
) -> DataClassificationCatalog:
    """加载数据分类与存储规则（F-DATA-04）。

    缺省路径为仓库/安装目录下的 ``config/data-classification.yaml``；
    配置非法时抛出 ``DataClassificationConfigError``，不静默降级。
    """
    from nom.adapters.data_classification_loader import load_data_classification

    resolved = path or (resource_dir() / "config" / "data-classification.yaml")
    return load_data_classification(resolved)


def build_data_catalog_probe(settings: Settings, *, data_dir: Path) -> DataCatalogProbe:
    """装配数据分类核验端口（只读探测文件系统与 SQLite）。"""
    from nom.adapters.data_catalog_probe import FilesystemSqliteCatalogProbe

    ts_dir = settings.data.ts_dir
    if not ts_dir.is_absolute():
        ts_dir = data_dir / ts_dir
    return FilesystemSqliteCatalogProbe(
        data_dir=data_dir,
        db_path=settings.data.db_path,
        ts_dir=ts_dir,
    )


def setup_logging(settings: Settings, *, to_file: bool = True) -> Path | None:
    """初始化日志；``--check`` 等只读模式必须传 ``to_file=False``。"""
    return setup_logging_impl(settings, create_platform(), to_file=to_file)


def _expected_head() -> str | None:
    """读取迁移脚本 head；脚本缺失时返回 ``None`` 而不是让自检崩溃。"""
    try:
        return expected_head()
    except Exception:  # noqa: BLE001 - 打包缺失脚本不应阻断启动
        _LOGGER.debug("无法读取迁移脚本 head", exc_info=True)
        return None


def apply_migrations(settings: Settings) -> Path | None:
    """启动流程：有变更时先备份，再升级到 head（C-DATA-08/10）。"""
    db_path = settings.data.db_path
    head = _expected_head()
    backup_path: Path | None = None
    if db_path.is_file():
        current = current_revision(db_path)
        if not is_known_revision(current):
            raise RuntimeError(
                f"数据库版本 {current} 高于当前程序支持的版本（{head}），请升级程序或恢复备份后重试"
            )
        if current != head:
            backup_path = create_backup(
                db_path,
                settings.data.backup_dir,
                settings.data.backup_keep,
                SystemClock().now_utc(),
            )
            _LOGGER.info("迁移前备份完成：%s", backup_path)
    upgrade_to_head(db_path)
    return backup_path


def _write_bootstrap_token(settings: Settings, token: str) -> None:
    """把首启随机口令写入 ``data_dir/bootstrap-token``（权限 0600）。"""
    import contextlib

    data_dir = settings.data.db_path.parent
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "bootstrap-token"
    path.write_text(token, encoding="utf-8")
    # Windows 上 chmod 受限，忽略；NTFS 默认 ACL 已限制为当前用户。
    with contextlib.suppress(OSError):
        path.chmod(0o600)


def initialize_users(
    settings: Settings,
    *,
    repository: UserRepository,
    rng: Rng,
    idgen: IdGen,
    clock: Clock,
) -> None:
    """首启用户初始化（F-SEC-01）：用户表为空时写入预置管理员。

    - 始终创建预置测试用户 ``admin`` / ``Nom@2026admin``（``is_first_login=0``），
      便于开发与自动化测试。
    - ``auth.bootstrap_admin == "random"`` 时额外生成随机口令并写入
      ``<data_dir>/bootstrap-token``（权限 0600），作为首启存档令牌；
      不创建同名用户，避免与预置 admin 冲突（见风险与待确认）。
    """
    from nom.domain.auth import generate_salt, hash_password

    if repository.count_users() > 0:
        _LOGGER.debug("用户表非空，跳过首启初始化")
        return

    now = clock.now_utc()
    salt = generate_salt(rng)
    repository.create_user(
        id=idgen.new_id(),
        username="admin",
        password_hash=hash_password("Nom@2026admin", salt),
        salt=salt.hex(),
        role="admin",
        is_first_login=False,
        now=now,
    )

    if settings.auth.bootstrap_admin == "random":
        _write_bootstrap_token(settings, rng.token_urlsafe(16))

    _LOGGER.info("首启用户已创建（预置 admin）")


def run_backup(settings: Settings) -> int:
    """``--backup`` 一次性动作：执行后退出，不启动服务（C-ARCH-15）。"""
    try:
        target = create_backup(
            settings.data.db_path,
            settings.data.backup_dir,
            settings.data.backup_keep,
            SystemClock().now_utc(),
        )
    except (OSError, sqlite3.Error) as exc:
        # ADR-0001：备份失败必须受控退出并说明原因，不静默降级。
        _LOGGER.error("备份失败：%s", exc)
        return EXIT_FAILED
    _LOGGER.info("备份完成：%s", target)
    return 0


def guard_filesystem(settings: Settings, platform: Platform) -> str | None:
    """启动前校验数据目录所在文件系统（C-DATA-16）。

    返回错误说明；``None`` 表示允许启动。网络文件系统上 WAL 会静默损坏，
    因此默认拒绝启动，而不是仅记录一条告警。
    """
    if not settings.platform.forbid_network_fs:
        return None
    data_dir = settings.platform.data_dir or platform.data_dir()
    probe = check_network_fs(platform, data_dir)
    return None if probe.ok else probe.detail


def resolve_listen_port(
    host: str,
    requested: int,
    *,
    strict: bool,
    attempts: int = PORT_DRIFT_ATTEMPTS,
) -> tuple[int | None, str | None]:
    """确定实际监听端口（C-ARCH-20）。

    严格模式（服务/容器）：端口被占用即拒绝启动。
    桌面模式：向后寻找可用端口，返回实际端口与漂移说明。
    返回 ``(实际端口或 None, 说明文本或 None)``。
    """
    probe = check_port(host, requested)
    if probe.ok:
        return requested, None
    if strict:
        return None, f"严格端口模式拒绝启动：{probe.detail}"
    drifted = find_free_port(host, requested + 1, attempts)
    if drifted is None:
        return None, f"从 {requested} 起连续 {attempts} 个端口均被占用，无法启动"
    return drifted, f"端口 {requested} 被占用，已漂移到 {drifted}"


def collect_checks(
    settings: Settings,
    *,
    platform: Platform | None = None,
    include_port: bool = False,
    strict_assets: bool = False,
    strict_models: bool = False,
) -> CheckReport:
    """执行只读自检；``--check`` 与 ``/api/health`` 共用（C-OBS-07）。

    ``include_port`` 仅用于 ``--check``：服务运行期间端口必然被自身占用。
    ``strict_assets`` / ``strict_models`` 在对应里程碑交付后置为真，
    当前阶段以信息项呈现，避免把"未交付"误报成"通过"。
    """
    platform = platform or create_platform()
    data_dir = settings.platform.data_dir or platform.data_dir()

    items: list[CheckItem] = [
        CheckItem("config", True, f"已加载 {settings.app.name} v{settings.app.version}"),
    ]
    for probe in (
        check_writable(data_dir),
        check_disk_space(data_dir),
        check_network_fs(platform, data_dir),
        check_db(
            settings.data.db_path,
            expected=_expected_head(),
            is_known=is_known_revision,
        ),
        check_locale(platform),
        check_glibc(platform),
        check_case_sensitivity(platform, data_dir),
    ):
        items.append(CheckItem(name=probe.name, ok=probe.ok, detail=probe.detail))

    items.append(_assets_item(strict_assets))
    items.append(_models_item(strict_models))
    if include_port:
        probe = check_port(settings.app.listen_host, settings.app.listen_port)
        items.append(CheckItem(name=probe.name, ok=probe.ok, detail=probe.detail))
    return summarize(items)


def _assets_item(strict: bool) -> CheckItem:
    """静态资源检查；M3 交付前作为信息项。"""
    root = resource_dir()
    index_ok = (root / "templates" / "index.html").is_file()
    static_dir = root / "static"
    static_ok = static_dir.is_dir() and any(static_dir.rglob("*"))
    if index_ok and static_ok:
        return CheckItem("assets", True, f"静态资源目录存在：{root}")
    detail = "静态产物尚未构建（M3 交付），当前不阻塞启动"
    return CheckItem("assets", ok=not strict, detail=detail)


def _models_item(strict: bool) -> CheckItem:
    """模型可加载性检查；M2 交付前作为信息项。"""
    models_dir = resource_dir() / "models"
    if models_dir.is_dir():
        return CheckItem("models", True, f"模型目录存在：{models_dir}")
    detail = "模型注册表尚未接入（M2 交付），当前无模型可加载"
    return CheckItem("models", ok=not strict, detail=detail)


def serve(settings: Settings) -> int:
    """启动 HTTP 服务（C-ARCH-14/16/20、C-OBS-05）。"""
    started = time.perf_counter()
    # 「关于」栏展示的本进程运行时间起点，须与 pages 路由使用同一单调时钟。
    process_started = time.monotonic()
    platform = create_platform()
    log_path = setup_logging(settings, to_file=True)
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

    try:
        apply_migrations(settings)
    except Exception as exc:  # noqa: BLE001 - 迁移失败必须拒绝启动
        _LOGGER.exception("数据库迁移失败，拒绝启动：%s", exc)
        return EXIT_FAILED

    # 首启用户初始化（F-SEC-01）
    idgen = create_idgen()
    clock = SystemClock()
    rng = SystemRng()
    try:
        from nom.adapters.auth_repository import AuthRepository

        auth_repo = AuthRepository(settings.data.db_path)
        initialize_users(settings, repository=auth_repo, rng=rng, idgen=idgen, clock=clock)
    except Exception as exc:  # noqa: BLE001 - 首启失败必须拒绝启动
        _LOGGER.exception("首启用户初始化失败，拒绝启动：%s", exc)
        return EXIT_FAILED

    try:
        data_catalog = (
            load_data_classification_config(),
            build_data_catalog_probe(settings, data_dir=data_dir),
        )
    except Exception as exc:  # noqa: BLE001 - 分类规则非法必须拒绝启动
        _LOGGER.exception("数据分类规则加载失败，拒绝启动：%s", exc)
        return EXIT_FAILED

    app = create_app(
        settings=settings,
        platform=platform,
        idgen=idgen,
        clock=clock,
        rng=rng,
        auth_repository=auth_repo,
        collect=lambda: collect_checks(settings, platform=platform),
        data_catalog=data_catalog,
        process_started=process_started,
    )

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

    uvicorn.run(app, host=host, port=port, log_config=None, access_log=False)
    return 0


def main(argv: list[str] | None = None) -> int:
    """``python -m nom`` 的入口（转调 CLI）。"""
    from nom.cli import main as cli_main

    return cli_main(argv)


def resource_dir() -> Path:
    """返回静态资源根目录（开发态为仓库根；打包后由构建脚本注入）。"""
    return Path(__file__).resolve().parents[2]
