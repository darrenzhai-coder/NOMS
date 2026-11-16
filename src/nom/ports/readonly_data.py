"""只读数据查询端口（F-DATA-02、ADR-0016）。

应用层只依赖本协议；SQLite/Parquet 的具体读取由适配器实现。
所有 DTO 为不可变 dataclass，禁止跨层传递裸 dict。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

__all__ = [
    "EquipmentRecord",
    "QualityRecord",
    "ReadonlyDataRepository",
    "TimeSeriesPoint",
]


@dataclass(frozen=True, slots=True)
class EquipmentRecord:
    """设备台账只读记录。"""

    id: str
    system_id: str
    code: str
    name: str
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class TimeSeriesPoint:
    """时序数据点（已落库内容）。"""

    equipment_id: str
    sensor_id: str
    metric: str
    observed_at: str
    value: float
    quality: str
    unit: str


@dataclass(frozen=True, slots=True)
class QualityRecord:
    """质量位记录。"""

    equipment_id: str
    sensor_id: str
    observed_at: str
    grade: str
    reasons: str


@runtime_checkable
class ReadonlyDataRepository(Protocol):
    """只读数据访问协议。

    实现方不得提供写方法；查询失败由实现抛出 ``RuntimeError``。
    """

    def list_equipment(
        self,
        *,
        system_id: str | None,
        code: str | None,
        name: str | None,
        offset: int,
        limit: int,
    ) -> tuple[tuple[EquipmentRecord, ...], int]:
        """分页查询设备，返回（当前页, 总数）。"""
        ...

    def get_equipment(self, equipment_id: str) -> EquipmentRecord | None:
        """按 id 查询设备；不存在返回 ``None``。"""
        ...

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
        """按设备/测点/时间范围分页查询时序数据。"""
        ...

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
        """按设备/测点/时间范围分页查询质量位。"""
        ...
