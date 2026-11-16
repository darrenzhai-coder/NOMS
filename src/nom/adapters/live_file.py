"""文件导入数据源适配器（F-DATA-01、C-DATA-17）。

从 CSV 文件按时间区间读取遥测数据快照（不做 inotify 轮询）。
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from datetime import UTC, datetime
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

__all__ = ["LiveFileDataSource"]


class LiveFileDataSource(DataSource):
    """文件导入数据源。

    从 ``watch_dir / f"{equipment_id}.csv"`` 读取 CSV 快照，
    按 ``observed_at`` 列过滤区间。
    仅读取已存在的快照文件，不做 inotify 轮询。
    """

    __slots__ = ("_watch_dir", "_clock", "_idgen", "_encoding")

    def __init__(
        self,
        watch_dir: Path,
        clock: Clock,
        idgen: IdGen,
        encoding: str = "utf-8",
    ) -> None:
        self._watch_dir = watch_dir
        self._clock = clock
        self._idgen = idgen
        self._encoding = encoding

    @property
    def kind(self) -> str:
        return DataSourceKind.LIVE_FILE

    @property
    def is_available(self) -> bool:
        return self._watch_dir.is_dir()

    def query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """查询指定设备、测点、时间区间的遥测数据。

        CSV schema: ``sensor_id,metric,observed_at,value``
        时间戳格式 ISO 8601。
        如果文件不存在，返回空 batch。
        """
        if not self.is_available:
            raise DataSourceError(
                source="live_file",
                message="数据源不可用（watch_dir 不存在）",
            )
        file_path = self._watch_dir / f"{equipment_id}.csv"
        if not file_path.is_file():
            return TelemetryBatch(
                equipment_id=equipment_id,
                window_start=start,
                window_end=end,
                points=(),
                quality_source="absent",
            )

        sensor_filter = set(sensor_ids) if sensor_ids else None
        points: list[DataPoint] = []

        try:
            with open(file_path, encoding=self._encoding) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    sensor_id = row.get("sensor_id", "")
                    if sensor_filter and sensor_id not in sensor_filter:
                        continue
                    observed_at_str = row.get("observed_at", "")
                    try:
                        obs_dt = datetime.fromisoformat(observed_at_str)
                    except ValueError:
                        continue
                    # 统一转为 UTC 时区感知时间再比较
                    if obs_dt.tzinfo is None:
                        obs_dt = obs_dt.replace(tzinfo=UTC)
                    if obs_dt < start or obs_dt >= end:
                        continue
                    metric = row.get("metric", "")
                    try:
                        value = float(row.get("value", "0"))
                    except ValueError:
                        continue
                    points.append(
                        DataPoint(
                            sensor_id=sensor_id,
                            metric=metric,
                            observed_at=obs_dt,
                            value=value,
                            quality="unknown",
                            time_source=getattr(self._clock, "time_source", "local"),
                        )
                    )
        except OSError as exc:
            raise DataSourceError(
                source="live_file",
                message=f"读取文件失败: {exc}",
                detail={"file": str(file_path)},
            ) from exc

        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=tuple(sorted(points, key=lambda p: p.observed_at)),
            quality_source="absent",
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
        """释放资源（无资源需释放）。"""
        pass
