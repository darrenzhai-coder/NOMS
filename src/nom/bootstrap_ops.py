"""启动运维动作（从 ``bootstrap`` 下沉，C-ARCH-15/16/20、C-DATA-16）。

包含迁移、首启用户、备份/恢复、文件系统守卫与端口确定；
``bootstrap`` re-export 以保持既有公共 API。
"""

from __future__ import annotations

import contextlib
import logging
import sqlite3
from pathlib import Path

from nom.adapters.audit_cli import record_cli_audit
from nom.adapters.clock_system import SystemClock
from nom.adapters.probes import check_network_fs, check_port, find_free_port
from nom.application.config import Settings
from nom.db.backup import (
    AUDIT_ARCHIVE_DIR,
    AuditArchiveError,
    ManifestError,
    create_backup,
    restore_from,
)
from nom.db.schema import (
    current_revision,
    expected_head,
    is_known_revision,
    upgrade_to_head,
)
from nom.domain.audit import AuditAction, AuditResult
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen
from nom.ports.platform import Platform
from nom.ports.rng import Rng

__all__ = [
    "EXIT_FAILED",
    "PORT_DRIFT_ATTEMPTS",
    "apply_migrations",
    "guard_filesystem",
    "initialize_users",
    "resolve_listen_port",
    "run_backup",
    "run_restore",
]

EXIT_FAILED = 1

# 桌面模式端口漂移的最大尝试次数（C-ARCH-20）
PORT_DRIFT_ATTEMPTS = 20

_LOGGER = logging.getLogger("nom.bootstrap_ops")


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
    """首启用户初始化（F-SEC-01）：用户表为空时写入预置管理员。"""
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
        created_by="bootstrap",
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
        record_cli_audit(
            settings,
            AuditAction.BACKUP_CREATE,
            AuditResult.FAILURE,
            '{"reason":"backup_failed"}',
        )
        return EXIT_FAILED
    _LOGGER.info("备份完成：%s", target)
    record_cli_audit(
        settings,
        AuditAction.BACKUP_CREATE,
        AuditResult.SUCCESS,
        f'{{"backup":"{target.name}"}}',
    )
    return 0


def run_restore(settings: Settings, backup_path: Path) -> int:
    """``--restore`` 一次性动作：从备份恢复后退出（C-ARCH-15）。"""
    db_path = settings.data.db_path
    audit_archive_dir = settings.data.backup_dir / AUDIT_ARCHIVE_DIR

    try:
        restore_from(
            backup_path=backup_path,
            db_path=db_path,
            audit_archive_dir=audit_archive_dir,
            now=SystemClock().now_utc(),
        )
    except ManifestError as exc:
        _LOGGER.error("恢复失败（manifest 校验）：%s", exc)
        record_cli_audit(
            settings,
            AuditAction.RESTORE_EXECUTE,
            AuditResult.FAILURE,
            '{"reason":"manifest_invalid"}',
        )
        return EXIT_FAILED
    except (OSError, sqlite3.Error, AuditArchiveError) as exc:
        _LOGGER.error("恢复失败：%s", exc)
        record_cli_audit(
            settings,
            AuditAction.RESTORE_EXECUTE,
            AuditResult.FAILURE,
            '{"reason":"restore_failed"}',
        )
        return EXIT_FAILED
    _LOGGER.info("恢复完成：%s → %s", backup_path, db_path)
    record_cli_audit(
        settings,
        AuditAction.RESTORE_EXECUTE,
        AuditResult.SUCCESS,
        f'{{"backup":"{backup_path.name}"}}',
    )
    return 0


def guard_filesystem(settings: Settings, platform: Platform) -> str | None:
    """启动前校验数据目录所在文件系统（C-DATA-16）。"""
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
    """确定实际监听端口（C-ARCH-20）。"""
    probe = check_port(host, requested)
    if probe.ok:
        return requested, None
    if strict:
        return None, f"严格端口模式拒绝启动：{probe.detail}"
    drifted = find_free_port(host, requested + 1, attempts)
    if drifted is None:
        return None, f"从 {requested} 起连续 {attempts} 个端口均被占用，无法启动"
    return drifted, f"端口 {requested} 被占用，已漂移到 {drifted}"
