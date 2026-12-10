"""数据源按时间窗口迭代的公共实现（C-ARCH-04）。

四类数据源适配器（文件回放/实时文件/仿真/外部只读）共享同一窗口切分逻辑，
避免各实现窗口边界不一致。
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime

from nom.ports.data_source import TelemetryBatch

__all__ = ["iter_time_windows"]

WindowQuery = Callable[[str, tuple[str, ...], datetime, datetime], TelemetryBatch]


def iter_time_windows(
    query: WindowQuery,
    equipment_id: str,
    sensor_ids: tuple[str, ...],
    start: datetime,
    end: datetime,
    window_seconds: int = 3600,
) -> Iterator[TelemetryBatch]:
    """按 ``window_seconds`` 切分 ``[start, end)`` 并逐窗查询。"""
    current = start.timestamp()
    end_ts = end.timestamp()
    while current < end_ts:
        window_end_ts = min(current + window_seconds, end_ts)
        batch = query(
            equipment_id,
            sensor_ids,
            datetime.fromtimestamp(current),
            datetime.fromtimestamp(window_end_ts),
        )
        if batch.points:
            yield batch
        current = window_end_ts
