"""运维数据模型与生命周期元数据（F-DATA-06，GB/T 46129 6.2.3）。

四个聚合根：MaintenanceRecord / InspectionRecord / SparePart / LubricationRecord。
生命周期元数据通过 Equipment.lifecycle 字段承载。
关联通过 equipment_id + recorded_at 时间窗口建立，不引入显式外键。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import Enum

__all__ = [
    # 生命周期
    "Lifecycle",
    # 聚合根
    "MaintenanceRecord",
    "InspectionRecord",
    "SparePart",
    "LubricationRecord",
    "OperationsRecord",
    # 枚举
    "MaintenanceType",
    "InspectionType",
    "SparePartStatus",
    "LubricationType",
    "OperationsStatus",
    "OperationsSource",
]


# ---------------------------------------------------------------------------
# 枚举：运维数据类型 / 状态 / 来源
# ---------------------------------------------------------------------------


class MaintenanceType(str, Enum):
    """维修工单类型。"""

    PREVENTIVE = "preventive"
    CORRECTIVE = "corrective"
    OVERHAUL = "overhaul"
    EMERGENCY = "emergency"


class InspectionType(str, Enum):
    """巡检记录类型。"""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SPECIAL = "special"


class SparePartStatus(str, Enum):
    """备件状态。"""

    IN_STOCK = "in_stock"
    LOW_STOCK = "low_stock"
    OUT_OF_STOCK = "out_of_stock"
    REORDERED = "reordered"


class LubricationType(str, Enum):
    """润滑记录类型。"""

    ROUTINE = "routine"
    CONDITION_BASED = "condition_based"


class OperationsStatus(str, Enum):
    """运维记录状态。"""

    DRAFT = "draft"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class OperationsSource(str, Enum):
    """运维数据来源。"""

    MANUAL = "manual"
    IMPORT = "import"
    INTEGRATED = "integrated"


# ---------------------------------------------------------------------------
# 生命周期值对象
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Lifecycle:
    """设备生命周期元数据（值对象）。

    字段全部可空；未登记时 operating_hours 为 0。
    """

    installed_at: datetime | None = None
    commissioned_at: datetime | None = None
    decommissioned_at: datetime | None = None
    operating_hours: int = 0
    last_overhaul_at: datetime | None = None

    def with_hours(self, hours: int) -> Lifecycle:
        """返回运行小时数更新后的新实例。"""
        return replace(self, operating_hours=hours)


# ---------------------------------------------------------------------------
# 聚合根内容 dataclass（禁止裸 dict）
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class MaintenanceContent:
    """维修工单结构化内容。"""

    work_order_id: str = ""
    description: str = ""
    parts_used: list[str] = field(default_factory=list)
    duration_minutes: int = 0


@dataclass(frozen=True, slots=True)
class InspectionContent:
    """巡检记录结构化内容。"""

    checklist_id: str = ""
    findings: str = ""
    passed: bool = True
    notes: str = ""


@dataclass(frozen=True, slots=True)
class SparePartContent:
    """备件台账结构化内容。"""

    part_number: str = ""
    part_name: str = ""
    specification: str = ""
    quantity: int = 0
    unit: str = ""
    supplier: str = ""


@dataclass(frozen=True, slots=True)
class LubricationContent:
    """润滑记录结构化内容。"""

    lubricant_type: str = ""
    amount_liters: float = 0.0
    method: str = ""
    point: str = ""


# ---------------------------------------------------------------------------
# 聚合根：运维记录
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class MaintenanceRecord:
    """维修工单（聚合根）。"""

    id: str
    equipment_id: str
    type: MaintenanceType
    recorded_at: datetime
    operator_id: str
    content: MaintenanceContent
    attachments: list[str] = field(default_factory=list)
    status: OperationsStatus = OperationsStatus.CONFIRMED
    source: OperationsSource = OperationsSource.MANUAL
    content_sha256: str = ""


@dataclass(frozen=True, slots=True)
class InspectionRecord:
    """巡检记录（聚合根）。"""

    id: str
    equipment_id: str
    type: InspectionType
    recorded_at: datetime
    operator_id: str
    content: InspectionContent
    attachments: list[str] = field(default_factory=list)
    status: OperationsStatus = OperationsStatus.CONFIRMED
    source: OperationsSource = OperationsSource.MANUAL
    content_sha256: str = ""


@dataclass(frozen=True, slots=True)
class SparePart:
    """备件台账（聚合根）。"""

    id: str
    equipment_id: str
    type: SparePartStatus
    recorded_at: datetime
    operator_id: str
    content: SparePartContent
    attachments: list[str] = field(default_factory=list)
    status: OperationsStatus = OperationsStatus.CONFIRMED
    source: OperationsSource = OperationsSource.MANUAL
    content_sha256: str = ""


@dataclass(frozen=True, slots=True)
class LubricationRecord:
    """润滑记录（聚合根）。"""

    id: str
    equipment_id: str
    type: LubricationType
    recorded_at: datetime
    operator_id: str
    content: LubricationContent
    attachments: list[str] = field(default_factory=list)
    status: OperationsStatus = OperationsStatus.CONFIRMED
    source: OperationsSource = OperationsSource.MANUAL
    content_sha256: str = ""


# 运维记录联合类型
OperationsRecord = MaintenanceRecord | InspectionRecord | SparePart | LubricationRecord
