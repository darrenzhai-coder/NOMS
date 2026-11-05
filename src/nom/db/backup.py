"""备份框架：在线备份 API + 保留策略（Q-05 决策）。

- 只使用 SQLite 在线备份 API，避免直接复制 WAL 状态下的主库文件。
- 备份是「一次性动作」，可被 systemd timer / 容器入口复用（C-PKG-17）。
- 恢复会回滚 ``audit_log``（Q-04 未闭环），因此恢复流程在 M2 才开放。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from nom.db.engine import BUSY_TIMEOUT_MS, connect_readonly

__all__ = ["BACKUP_GLOB", "backup_name", "create_backup", "list_backups", "prune"]

BACKUP_GLOB = "nom-*.db"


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
