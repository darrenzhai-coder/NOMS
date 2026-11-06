"""领域层：纯逻辑（规则、健康、特征、分类法）。

禁止依赖框架与基础设施（C-ARCH-01）。
"""

from __future__ import annotations

from nom.domain.codes import (
    EquipmentCode,
    EquipmentCodeGenerator,
    EquipmentStatus,
    SensorStatus,
    SiteCode,
    SystemCode,
    SystemKind,
)
from nom.domain.entities import (
    Component,
    Equipment,
    Sensor,
    Site,
    System,
)

__all__ = [
    "Component",
    "Equipment",
    "EquipmentCode",
    "EquipmentCodeGenerator",
    "EquipmentStatus",
    "Sensor",
    "SensorStatus",
    "Site",
    "SiteCode",
    "System",
    "SystemCode",
    "SystemKind",
]
