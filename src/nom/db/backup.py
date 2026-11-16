"""备份框架：在线备份 API + 保留策略 + 恢复功能（Q-05 决策）。

- 只使用 SQLite 在线备份 API，避免直接复制 WAL 状态下的主库文件。
- 备份是「一次性动作」，可被 systemd timer / 容器入口复用（C-PKG-17）。
- 恢复前导出审计段、恢复后合并（D4 决策；见 ADR-0015）。
- 恢复流程：manifest 校验 → 恢复前自动备份 → 恢复数据库 → 审计合并。
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from nom.db.audit_archive import (
    AuditArchiveError,
    export_audit_segment,
    import_audit_segment,
)
from nom.db.engine import BUSY_TIMEOUT_MS, connect, connect_readonly

__all__ = [
    "BACKUP_GLOB",
    "MANIFEST_NAME",
    "AUDIT_ARCHIVE_DIR",
    "AuditArchiveError",
    "ManifestError",
    "backup_name",
    "create_backup",
    "create_backup_with_manifest",
    "export_audit_segment",
    "import_audit_segment",
    "list_backups",
    "manifest_path_for",
    "prune",
    "read_manifest",
    "restore_from",
    "verify_manifest",
    "write_manifest",
]

_LOGGER = logging.getLogger("nom.db.backup")

BACKUP_GLOB = "nom-*.db"
MANIFEST_NAME = "manifest.json"
AUDIT_ARCHIVE_DIR = "audit-archive"


class ManifestError(Exception):
    """Manifest 校验失败。"""


def backup_name(now: datetime) -> str:
    """生成 ASCII 备份文件名：``nom-YYYYmmddTHHMMSSZ.db``。"""
    return f"nom-{now.strftime('%Y%m%dT%H%M%SZ')}.db"


def list_backups(backup_dir: Path) -> list[Path]:
    """按文件名倒序列出备份（时间戳命名，字典序即时间序）。"""
    if not backup_dir.is_dir():
        return []
    return sorted(backup_dir.glob(BACKUP_GLOB), reverse=True)


def prune(backup_dir: Path, keep: int) -> list[Path]:
    """只保留最近 ``keep`` 份备份，返回被删除的文件。"""
    if keep <= 0:
        raise ValueError("keep 必须为正整数")
    removed: list[Path] = []
    for stale in list_backups(backup_dir)[keep:]:
        stale.unlink(missing_ok=True)
        removed.append(stale)
    return removed


def create_backup(db_path: Path, backup_dir: Path, keep: int, now: datetime) -> Path:
    """在线备份主库到 ``backup_dir``，并执行保留策略。"""
    if not db_path.is_file():
        raise FileNotFoundError(f"数据库不存在，无法备份：{db_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / backup_name(now)
    if target.exists():
        raise FileExistsError(f"备份文件已存在：{target}")

    source = connect_readonly(db_path)
    try:
        destination = sqlite3.connect(target, timeout=BUSY_TIMEOUT_MS / 1000)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()

    prune(backup_dir, keep)
    return target


def manifest_path_for(backup_path: Path) -> Path:
    """返回备份对应的 manifest 路径。"""
    return backup_path.parent / MANIFEST_NAME


def write_manifest(backup_path: Path, *, version: str = "1.0") -> Path:
    """为备份文件生成 manifest（含 sha256 校验和）。"""
    if not backup_path.is_file():
        raise FileNotFoundError(f"备份文件不存在：{backup_path}")

    sha256 = hashlib.sha256()
    with open(backup_path, "rb") as f:
        while chunk := f.read(8192):
            sha256.update(chunk)

    manifest = {
        "sha256": sha256.hexdigest(),
        "size": backup_path.stat().st_size,
        "created_at": datetime.fromtimestamp(backup_path.stat().st_mtime, tz=UTC).isoformat(),
        "version": version,
        "backup_name": backup_path.name,
    }

    manifest_path = manifest_path_for(backup_path)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    _LOGGER.info("Manifest 已生成：%s", manifest_path)
    return manifest_path


def create_backup_with_manifest(db_path: Path, backup_dir: Path, keep: int, now: datetime) -> Path:
    """在线备份主库到 ``backup_dir``，生成 manifest，并执行保留策略。"""
    target = create_backup(db_path, backup_dir, keep, now)
    write_manifest(target)
    return target


def read_manifest(backup_path: Path) -> dict[str, object]:
    """读取备份对应的 manifest。"""
    manifest_path = manifest_path_for(backup_path)
    if not manifest_path.is_file():
        raise ManifestError(f"Manifest 不存在：{manifest_path}")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Manifest 格式错误：{exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError("Manifest 必须是 JSON 对象")
    return data


def verify_manifest(backup_path: Path) -> bool:
    """校验备份文件与 manifest 的 sha256 是否一致。"""
    manifest = read_manifest(backup_path)
    expected = manifest.get("sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        raise ManifestError("Manifest 中 sha256 无效")

    sha256 = hashlib.sha256()
    with open(backup_path, "rb") as f:
        while chunk := f.read(8192):
            sha256.update(chunk)
    actual = sha256.hexdigest()

    if actual != expected:
        raise ManifestError(f"校验失败：期望 {expected[:16]}...，实际 {actual[:16]}...")
    return True


def restore_from(
    backup_path: Path,
    db_path: Path,
    audit_archive_dir: Path,
    now: datetime,
) -> None:
    """从备份恢复数据库：manifest 校验 → 恢复前自动备份 → 恢复 → 审计合并。

    安全关键流程：
    1. 校验备份 manifest（sha256），损坏包拒绝恢复。
    2. 导出当前审计段到 audit-archive/（恢复前自动备份）。
    3. 用 SQLite 在线备份 API 恢复主库。
    4. 合并审计段，确保无断档。
    """
    if not backup_path.is_file():
        raise FileNotFoundError(f"备份文件不存在：{backup_path}")

    # Step 1: Manifest 校验
    _LOGGER.info("开始 manifest 校验：%s", backup_path)
    verify_manifest(backup_path)
    _LOGGER.info("Manifest 校验通过")

    # Step 2: 恢复前自动备份（审计段）
    if db_path.is_file():
        audit_backup = export_audit_segment(db_path, audit_archive_dir, now)
        _LOGGER.info("恢复前审计备份完成：%s", audit_backup)
    else:
        _LOGGER.warning("目标数据库不存在，跳过审计备份")

    # Step 3: 恢复数据库
    _LOGGER.info("开始恢复数据库：%s → %s", backup_path, db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    source = connect_readonly(backup_path)
    try:
        destination = connect(db_path)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()
    _LOGGER.info("数据库恢复完成：%s", db_path)

    # Step 4: 审计合并
    if db_path.is_file():
        audit_files = sorted(audit_archive_dir.glob("audit-*.jsonl"))
        if audit_files:
            latest_audit = audit_files[-1]
            imported = import_audit_segment(db_path, latest_audit)
            _LOGGER.info("审计合并完成：%d 条记录", imported)
        else:
            _LOGGER.warning("无审计备份文件，跳过合并")
