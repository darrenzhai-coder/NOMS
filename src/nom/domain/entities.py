"""领域层：设备四层实体 + 测点元数据（C-DOM-01、F-EQ-01）。

本模块按 ER 图定义 OSA-CBM 设备分层结构：
  Site > System > Equipment > Component；Sensor 挂在 Equipment 下。
所有实体为不可变 dataclass（frozen=True, slots=True），每次"修改"返回新实例。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from nom.domain.codes import (
    EquipmentCode,
    EquipmentStatus,
    SensorStatus,
    SiteCode,
    SystemCode,
    SystemKind,
)
from nom.ports.clock import Clock

__all__ = [
    "Site",
    "System",
    "Equipment",
    "Component",
    "Sensor",
]


# ---------------------------------------------------------------------------
# 四层实体
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Site:
    """厂区。"""

    id: str
    code: SiteCode
    name: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class System:
    """系统。"""

    id: str
    site_id: str
    code: SystemCode
    name: str
    kind: SystemKind


@dataclass(frozen=True, slots=True)
class Equipment:
    """设备主档（含软删除与乐观锁）。"""

    id: str
    system_id: str
    code: EquipmentCode
    name: str
    model: str | None = None
    category: str = ""
    rated_power: float | None = None
    design_life_hours: int | None = None
    status: EquipmentStatus = EquipmentStatus.ONLINE
    commissioned_at: datetime | None = None
    version: int = 1
    deleted_at: datetime | None = None

    def is_soft_deleted(self) -> bool:
        """是否已软删除。"""
        return self.deleted_at is not None

    def soft_delete(self, clock: Clock) -> Equipment:
        """软删除（返回新实例），历史诊断/预警/质量仍可回溯（AC-EQ-01）。"""
        return replace(
            self,
            deleted_at=clock.now_utc(),
            status=EquipmentStatus.DECOMMISSIONED,
        )

    def bump_version(self) -> Equipment:
        """乐观锁版本自增（返回新实例）。"""
        return replace(self, version=self.version + 1)


@dataclass(frozen=True, slots=True)
class Component:
    """部件。"""

    id: str
    equipment_id: str
    name: str
    kind: str = ""


@dataclass(frozen=True, slots=True)
class Sensor:
    """测点元数据。

    校验：range_min < range_max、sampling_interval_seconds > 0、
    metric 与 unit 非空。
    """

    id: str
    equipment_id: str
    component_id: str | None = None
    metric: str = ""
    unit: str = ""
    range_min: float = 0.0
    range_max: float = 100.0
    sampling_interval_seconds: int = 60
    status: SensorStatus = SensorStatus.ACTIVE

    def __post_init__(self) -> None:
        if self.range_min >= self.range_max:
            raise ValueError(
                f"range_min({self.range_min}) 必须 < range_max({self.range_max})"
            )
        if self.sampling_interval_seconds <= 0:
            raise ValueError("sampling_interval_seconds 必须 > 0")
        if not self.metric.strip():
            raise ValueError("metric 不能为空")
        if not self.unit.strip():
            raise ValueError("unit 不能为空")