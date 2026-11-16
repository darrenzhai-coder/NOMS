"""只读数据查询适配器（F-DATA-02、ADR-0016）。

- 设备/质量：SQLite 只读 URI；
- 时序：DuckDB 读取 ``<data_dir>/ts/<equipment_id>.parquet``；
- 不提供任何写方法，不修改数据库或文件。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from nom.ports.readonly_data import (
    EquipmentRecord,
    QualityRecord,
    TimeSeriesPoint,
)

__all__ = ["SqliteReadonlyDataRepository"]


class SqliteReadonlyDataRepository:
    """基于 SQLite + Parquet 的只读实现。"""

    __slots__ = ("_db_path", "_ts_dir")

    def __init__(self, db_path: Path, ts_dir: Path) -> None:
        self._db_path = db_path
        self._ts_dir = ts_dir

    # ------------------------------------------------------------------
    # 设备
    # ------------------------------------------------------------------
    def list_equipment(
        self,
        *,
        system_id: str | None,
        code: str | None,
        name: str | None,
        offset: int,
        limit: int,
    ) -> tuple[tuple[EquipmentRecord, ...], int]:
        conditions: list[str] = []
        params: list[object] = []
        for column, value in (("system_id", system_id), ("code", code), ("name", name)):
            if value:
                conditions.append(f"{column} = ?")
                params.append(value)
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total = int(
                conn.execute(f"SELECT COUNT(*) FROM equipment{where}", params).fetchone()[0]
            )
            rows = conn.execute(
                "SELECT id, system_id, code, name, created_at, updated_at "
                f"FROM equipment{where} ORDER BY id LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return tuple(EquipmentRecord(*row) for row in rows), total

    def get_equipment(self, equipment_id: str) -> EquipmentRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, system_id, code, name, created_at, updated_at "
                "FROM equipment WHERE id = ?",
                (equipment_id,),
            ).fetchone()
        return EquipmentRecord(*row) if row else None

    # ------------------------------------------------------------------
    # 时序
    # ------------------------------------------------------------------
    def query_time_series(
        self,
        *,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
        offset: int,
        limit: int,
    ) -> tuple[tuple[TimeSeriesPoint, ...], int]:
        file_path = self._ts_dir / f"{equipment_id}.parquet"
        if not file_path.is_file():
            return (), 0
        try:
            import duckdb
        except ImportError as exc:  # pragma: no cover - 依赖缺失时明确报错
            raise RuntimeError("DuckDB 不可用，无法查询时序数据") from exc

        clause = "equipment_id = ? AND observed_at >= ? AND observed_at < ?"
        params: list[object] = [
            str(file_path),
            equipment_id,
            start.isoformat(),
            end.isoformat(),
        ]
        if sensor_ids:
            placeholders = ", ".join("?" for _ in sensor_ids)
            clause += f" AND sensor_id IN ({placeholders})"
            params.extend(sensor_ids)

        conn = duckdb.connect(database=":memory:")
        try:
            total = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM read_parquet(?) WHERE {clause}",
                    params,
                ).fetchone()[0]
            )
            rows = conn.execute(
                "SELECT equipment_id, sensor_id, metric, observed_at, value, quality, "
                f"COALESCE(unit, '') FROM read_parquet(?) WHERE {clause} "
                "ORDER BY observed_at, sensor_id LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        finally:
            conn.close()
        return tuple(TimeSeriesPoint(*row) for row in rows), total

    # ------------------------------------------------------------------
    # 质量
    # ------------------------------------------------------------------
    def query_quality(
        self,
        *,
        equipment_id: str,
        sensor_id: str | None,
        start: datetime,
        end: datetime,
        offset: int,
        limit: int,
    ) -> tuple[tuple[QualityRecord, ...], int]:
        clause = "equipment_id = ? AND observed_at >= ? AND observed_at < ?"
        params: list[object] = [equipment_id, start.isoformat(), end.isoformat()]
        if sensor_id:
            clause += " AND sensor_id = ?"
            params.append(sensor_id)
        with self._connect() as conn:
            if not self._has_table(conn, "data_quality"):
                return (), 0
            total = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM data_quality WHERE {clause}", params
                ).fetchone()[0]
            )
            rows = conn.execute(
                "SELECT equipment_id, sensor_id, observed_at, grade, COALESCE(reasons, '') "
                f"FROM data_quality WHERE {clause} "
                "ORDER BY observed_at, sensor_id LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return tuple(QualityRecord(*row) for row in rows), total

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        if not self._db_path.is_file():
            raise RuntimeError(f"数据库不存在：{self._db_path}")
        uri = f"file:{self._db_path.as_posix()}?mode=ro"
        return sqlite3.connect(uri, uri=True, timeout=2.0)

    @staticmethod
    def _has_table(conn: sqlite3.Connection, name: str) -> bool:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (name,),
        ).fetchone()
        return row is not None
