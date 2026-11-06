"""回放数据源适配器（F-DATA-01）。

从 Parquet 文件按时间区间读取历史遥测数据。
DuckDB 为可选依赖，不可用时 ``is_available=False``。
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from nom.ports.clock import Clock
from nom.ports.data_source import (
    DataPoint,
    DataSource,
    DataSourceError,
    DataSourceKind,
    TelemetryBatch,
)
from nom.ports.idgen import IdGen

__all__ = ["ReplayDataSource"]

# DuckDB 为可选依赖
try:
    import duckdb

    _DUCKDB_AVAILABLE = True
except ImportError:
    _DUCKDB_AVAILABLE = False


class ReplayDataSource(DataSource):
    """回放数据源。

    从 ``base_dir / f"{equipment_id}.parquet"`` 读取，
    用 DuckDB 按时间区间过滤。
    """

    __slots__ = ("_base_dir", "_clock", "_idgen", "_conn")

    def __init__(
        self,
        base_dir: Path,
        clock: Clock,
        idgen: IdGen,
    ) -> None:
        self._base_dir = base_dir
        self._clock = clock
        self._idgen = idgen
        self._conn = None
        if _DUCKDB_AVAILABLE:
            try:
                self._conn = duckdb.connect(database=":memory:", read_only=True)
            except Exception:
                self._conn = None

    @property
    def kind(self) -> str:
        return DataSourceKind.REPLAY

    @property
    def is_available(self) -> bool:
        return _DUCKDB_AVAILABLE and self._base_dir.is_dir()

    def query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """查询指定设备、测点、时间区间的遥测数据。

        如果文件不存在，返回空 batch。
        """
        if not self.is_available:
            raise DataSourceError(
                source="replay",
                message="数据源不可用（DuckDB 不可用或 base_dir 不存在）",
            )
        file_path = self._base_dir / f"{equipment_id}.parquet"
        if not file_path.is_file():
            return TelemetryBatch(
                equipment_id=equipment_id,
                window_start=start,
                window_end=end,
                points=(),
            )

        if self._conn is None:
            return TelemetryBatch(
                equipment_id=equipment_id,
                window_start=start,
                window_end=end,
                points=(),
            )

        start_str = start.isoformat()
        end_str = end.isoformat()

        # 构建查询
        query = f"""
            SELECT sensor_id, metric, observed_at, value
            FROM read_parquet(?)
            WHERE observed_at >= ? AND observed_at < ?
        """
        params: list[str | float] = [str(file_path), start_str, end_str]

        if sensor_ids:
            placeholders = ",".join("?" for _ in sensor_ids)
            query += f" AND sensor_id IN ({placeholders})"
            params.extend(sensor_ids)

        query += " ORDER BY observed_at ASC"

        try:
            result = self._conn.execute(query, params).fetchall()
        except Exception as exc:
            raise DataSourceError(
                source="replay",
                message=f"查询失败: {exc}",
                detail={"equipment_id": equipment_id},
            ) from exc

        points: list[DataPoint] = []
        for row in result:
            sensor_id, metric, observed_at, value = row
            if isinstance(observed_at, str):
                obs_dt = datetime.fromisoformat(observed_at)
            else:
                obs_dt = observed_at
            points.append(
                DataPoint(
                    sensor_id=str(sensor_id),
                    metric=str(metric),
                    observed_at=obs_dt,
                    value=float(value),
                )
            )

        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=tuple(points),
        )

    def iter_batches(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
        window_seconds: int = 3600,
    ) -> Iterator[TelemetryBatch]:
        """按窗口迭代查询。"""
        current = start.timestamp()
        end_ts = end.timestamp()
        while current < end_ts:
            window_end_ts = min(current + window_seconds, end_ts)
            batch = self.query(
                equipment_id,
                sensor_ids,
                datetime.fromtimestamp(current),
                datetime.fromtimestamp(window_end_ts),
            )
            if batch.points:
                yield batch
            current = window_end_ts

    def close(self) -> None:
        """释放 DuckDB 连接。"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None