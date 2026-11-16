"""分级保留清理适配器（ADR-0018、GB/T 46129 7.4.2.7）。

实际删除 SQLite 行、Parquet/CSV 文件与对象文件；审计数据永不删除。
本模块只由 ``nom --cleanup`` 调用，不得在 ``--check`` 中使用。
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from nom.domain.retention import DataTier
from nom.ports.retention import RetentionRepository

__all__ = ["SqliteRetentionRepository"]

_LOGGER = logging.getLogger("nom.adapters.retention")

#: 结构化表 → 时间列。
_STRUCTURED_TABLES: tuple[tuple[str, str], ...] = (
    ("data_quality", "observed_at"),
    ("feature_set", "observed_at"),
    ("diagnosis_results", "observed_at"),
)


class SqliteRetentionRepository(RetentionRepository):
    """基于数据目录的清理实现。"""

    __slots__ = ("_db_path", "_data_dir", "_ts_dir", "_objects_dir")

    def __init__(self, db_path: Path, data_dir: Path) -> None:
        self._db_path = db_path
        self._data_dir = data_dir
        self._ts_dir = data_dir / "ts"
        self._objects_dir = data_dir / "objects"

    # ------------------------------------------------------------------
    # 端口实现
    # ------------------------------------------------------------------
    def count_expired(self, tier: DataTier, cutoff_iso: str) -> int:
        if tier is DataTier.AUDIT:
            return 0
        if tier is DataTier.TIME_SERIES:
            return len(self._expired_ts_files(cutoff_iso))
        if tier is DataTier.STRUCTURED:
            return self._count_structured(cutoff_iso)
        return self._count_objects(cutoff_iso)

    def purge_expired(self, tier: DataTier, cutoff_iso: str) -> int:
        if tier is DataTier.AUDIT:
            _LOGGER.info("审计数据不参与自动清理，已跳过")
            return 0
        if tier is DataTier.TIME_SERIES:
            return self._purge_ts_files(cutoff_iso)
        if tier is DataTier.STRUCTURED:
            return self._purge_structured(cutoff_iso)
        return self._purge_objects(cutoff_iso)

    def usage_bytes(self) -> int:
        """遍历数据目录统计实际占用。"""
        if not self._data_dir.exists():
            return 0
        total = 0
        for path in self._data_dir.rglob("*"):
            try:
                if path.is_file():
                    total += path.stat().st_size
            except OSError:
                continue
        return total

    # ------------------------------------------------------------------
    # 时序文件
    # ------------------------------------------------------------------
    def _expired_ts_files(self, cutoff_iso: str) -> list[Path]:
        if not self._ts_dir.is_dir():
            return []
        cutoff = _parse_cutoff(cutoff_iso)
        files: list[Path] = []
        for path in sorted(self._ts_dir.iterdir()):
            if not path.is_file() or path.suffix not in {".parquet", ".csv"}:
                continue
            try:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=cutoff.tzinfo)
            except OSError:
                continue
            if mtime < cutoff:
                files.append(path)
        return files

    def _purge_ts_files(self, cutoff_iso: str) -> int:
        removed = 0
        for path in self._expired_ts_files(cutoff_iso):
            try:
                path.unlink()
                removed += 1
            except OSError as exc:
                _LOGGER.warning("时序文件删除失败：%s（%s）", path, exc)
        return removed

    # ------------------------------------------------------------------
    # 结构化
    # ------------------------------------------------------------------
    def _count_structured(self, cutoff_iso: str) -> int:
        if not self._db_path.is_file():
            return 0
        total = 0
        with self._connect() as conn:
            for table, column in _STRUCTURED_TABLES:
                if not self._has_table(conn, table):
                    continue
                row = conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {column} < ?", (cutoff_iso,)
                ).fetchone()
                total += int(row[0])
        return total

    def _purge_structured(self, cutoff_iso: str) -> int:
        if not self._db_path.is_file():
            return 0
        removed = 0
        with self._connect() as conn:
            for table, column in _STRUCTURED_TABLES:
                if not self._has_table(conn, table):
                    continue
                cursor = conn.execute(f"DELETE FROM {table} WHERE {column} < ?", (cutoff_iso,))
                removed += int(cursor.rowcount or 0)
            conn.commit()
        return removed

    # ------------------------------------------------------------------
    # 非结构化
    # ------------------------------------------------------------------
    def _expired_objects(self, cutoff_iso: str) -> list[tuple[str, str]]:
        if not self._db_path.is_file():
            return []
        with self._connect() as conn:
            if not self._has_table(conn, "objects"):
                return []
            rows = conn.execute(
                "SELECT id, storage_path FROM objects WHERE created_at < ?", (cutoff_iso,)
            ).fetchall()
        return [(str(row[0]), str(row[1])) for row in rows]

    def _count_objects(self, cutoff_iso: str) -> int:
        return len(self._expired_objects(cutoff_iso))

    def _purge_objects(self, cutoff_iso: str) -> int:
        expired = self._expired_objects(cutoff_iso)
        if not expired:
            return 0
        removed_files = 0
        for _object_id, storage_path in expired:
            target = (self._objects_dir / storage_path).resolve()
            try:
                if target.is_file() and self._objects_dir.resolve() in target.parents:
                    target.unlink()
                    removed_files += 1
            except OSError as exc:
                _LOGGER.warning("对象文件删除失败：%s（%s）", storage_path, exc)
        with self._connect() as conn:
            conn.executemany("DELETE FROM objects WHERE id = ?", [(item[0],) for item in expired])
            conn.commit()
        return len(expired)

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path, timeout=5.0)

    @staticmethod
    def _has_table(conn: sqlite3.Connection, name: str) -> bool:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (name,),
        ).fetchone()
        return row is not None


def _parse_cutoff(cutoff_iso: str) -> datetime:
    value = datetime.fromisoformat(cutoff_iso)
    if value.tzinfo is None:
        raise ValueError("cutoff 必须带时区")
    return value
