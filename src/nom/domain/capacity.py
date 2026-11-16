"""容量规格与 OSA-CBM 四层映射（F-SYS-11、GB/T 46129—2025 7.4.1.1）。

OSA-CBM 四层映射：
- asset（资产层）：单台设备/测点
- component（组件层）：设备子系统
- system（系统层）：工艺系统
- subsystem（子系统层）：跨系统关联

容量规格用于架构容量适配，确保平台在实测性能阈值内运行。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

__all__ = ["OsaCbmLayer", "CapacitySpec"]


class OsaCbmLayer(StrEnum):
    """OSA-CBM 四层映射（GB/T 46129 7.4.1.1）。

    层级从底向上：asset → component → subsystem → system。
    每层对应不同的数据采集、特征计算与诊断粒度。
    """

    ASSET = "asset"
    COMPONENT = "component"
    SUBSYSTEM = "subsystem"
    SYSTEM = "system"

    @property
    def display_name(self) -> str:
        """中文显示名。"""
        return _LAYER_DISPLAY[self]

    @property
    def order(self) -> int:
        """层级序号（从 0 开始，asset 最低）。"""
        return _LAYER_ORDER[self]

    @property
    def parent_layer(self) -> OsaCbmLayer | None:
        """父层级（若无则返回 None）。"""
        return _PARENT_LAYER.get(self)

    @property
    def child_layers(self) -> tuple[OsaCbmLayer, ...]:
        """子层级集合。"""
        return _CHILD_LAYERS.get(self, ())

    def is_above(self, other: OsaCbmLayer) -> bool:
        """判断本层级是否高于另一层级。"""
        return self.order > other.order

    def is_below(self, other: OsaCbmLayer) -> bool:
        """判断本层级是否低于另一层级。"""
        return self.order < other.order


#: 层级中文显示名
_LAYER_DISPLAY: dict[OsaCbmLayer, str] = {
    OsaCbmLayer.ASSET: "资产层",
    OsaCbmLayer.COMPONENT: "组件层",
    OsaCbmLayer.SUBSYSTEM: "子系统层",
    OsaCbmLayer.SYSTEM: "系统层",
}

#: 层级序号（从 0 开始）
_LAYER_ORDER: dict[OsaCbmLayer, int] = {
    OsaCbmLayer.ASSET: 0,
    OsaCbmLayer.COMPONENT: 1,
    OsaCbmLayer.SUBSYSTEM: 2,
    OsaCbmLayer.SYSTEM: 3,
}

#: 父层级映射
_PARENT_LAYER: dict[OsaCbmLayer, OsaCbmLayer] = {
    OsaCbmLayer.COMPONENT: OsaCbmLayer.ASSET,
    OsaCbmLayer.SUBSYSTEM: OsaCbmLayer.COMPONENT,
    OsaCbmLayer.SYSTEM: OsaCbmLayer.SUBSYSTEM,
}

#: 子层级映射
_CHILD_LAYERS: dict[OsaCbmLayer, tuple[OsaCbmLayer, ...]] = {
    OsaCbmLayer.ASSET: (OsaCbmLayer.COMPONENT,),
    OsaCbmLayer.COMPONENT: (OsaCbmLayer.SUBSYSTEM,),
    OsaCbmLayer.SUBSYSTEM: (OsaCbmLayer.SYSTEM,),
    OsaCbmLayer.SYSTEM: (),
}


@dataclass(frozen=True, slots=True)
class CapacitySpec:
    """容量规格（不可变值对象）。

    定义单层级的容量上限，用于架构容量适配与性能基准校验。
    所有数值均为该层级的最大允许值。
    """

    layer: OsaCbmLayer
    max_equipment: int
    max_sensors: int
    max_data_points_per_sec: int
    storage_gb: float
    note: str = ""

    def __post_init__(self) -> None:
        """校验字段合法性。"""
        if self.max_equipment <= 0:
            raise ValueError(f"max_equipment 必须 > 0，当前值: {self.max_equipment}")
        if self.max_sensors <= 0:
            raise ValueError(f"max_sensors 必须 > 0，当前值: {self.max_sensors}")
        if self.max_data_points_per_sec <= 0:
            raise ValueError(
                f"max_data_points_per_sec 必须 > 0，当前值: {self.max_data_points_per_sec}"
            )
        if self.storage_gb <= 0:
            raise ValueError(f"storage_gb 必须 > 0，当前值: {self.storage_gb}")

    def to_dict(self) -> dict[str, object]:
        """序列化为字典（用于 API 响应）。"""
        return {
            "layer": self.layer.value,
            "layer_display": self.layer.display_name,
            "max_equipment": self.max_equipment,
            "max_sensors": self.max_sensors,
            "max_data_points_per_sec": self.max_data_points_per_sec,
            "storage_gb": self.storage_gb,
            "note": self.note,
        }


@dataclass(frozen=True, slots=True)
class CapacityUsage:
    """当前容量使用情况（不可变值对象）。"""

    current_equipment: int = 0
    current_sensors: int = 0
    current_data_points_per_sec: int = 0
    storage_used_gb: float = 0.0

    def __post_init__(self) -> None:
        """校验字段合法性。"""
        if self.current_equipment < 0:
            raise ValueError(f"current_equipment 必须 >= 0，当前值: {self.current_equipment}")
        if self.current_sensors < 0:
            raise ValueError(f"current_sensors 必须 >= 0，当前值: {self.current_sensors}")
        if self.current_data_points_per_sec < 0:
            raise ValueError(
                f"current_data_points_per_sec 必须 >= 0，当前值: {self.current_data_points_per_sec}"
            )
        if self.storage_used_gb < 0:
            raise ValueError(f"storage_used_gb 必须 >= 0，当前值: {self.storage_used_gb}")


@dataclass(frozen=True, slots=True)
class CapacityValidationResult:
    """容量校验结果（不可变值对象）。"""

    spec: CapacitySpec
    usage: CapacityUsage
    equipment_utilization: float  # 0.0 ~ 1.0+
    sensor_utilization: float
    data_rate_utilization: float
    storage_utilization: float
    is_over_limit: bool
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def max_utilization(self) -> float:
        """最大利用率（用于快速判断是否超阈值）。"""
        return max(
            self.equipment_utilization,
            self.sensor_utilization,
            self.data_rate_utilization,
            self.storage_utilization,
        )

    def to_dict(self) -> dict[str, object]:
        """序列化为字典。"""
        return {
            "spec": self.spec.to_dict(),
            "usage": {
                "current_equipment": self.usage.current_equipment,
                "current_sensors": self.usage.current_sensors,
                "current_data_points_per_sec": self.usage.current_data_points_per_sec,
                "storage_used_gb": self.usage.storage_used_gb,
            },
            "utilization": {
                "equipment": round(self.equipment_utilization, 4),
                "sensor": round(self.sensor_utilization, 4),
                "data_rate": round(self.data_rate_utilization, 4),
                "storage": round(self.storage_utilization, 4),
            },
            "is_over_limit": self.is_over_limit,
            "max_utilization": round(self.max_utilization, 4),
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }
