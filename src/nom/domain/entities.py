"""领域层：设备四层实体 + 测点元数据（C-DOM-01、F-EQ-01）。

本模块按 ER 图定义 OSA-CBM 设备分层结构：
  Site > System > Equipment > Component；Sensor 挂在 Equipment 下。
所有实体为不可变 dataclass（frozen=True, slots=True），每次"修改"返回新实例。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

from nom.domain.codes import (
    EquipmentCode,
    EquipmentStatus,
    SensorStatus,
    SiteCode,
    SystemCode,
    SystemKind,
)
from nom.domain.operations import Lifecycle
from nom.ports.clock import Clock

__all__ = [
    "Site",
    "System",
    "Equipment",
    "Component",
    "Sensor",
    "ObjectRef",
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
    """设备主档（含软删除与乐观锁、生命周期元数据）。"""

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
    lifecycle: Lifecycle = field(default_factory=Lifecycle)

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
            raise ValueError(f"range_min({self.range_min}) 必须 < range_max({self.range_max})")
        if self.sampling_interval_seconds <= 0:
            raise ValueError("sampling_interval_seconds 必须 > 0")
        if not self.metric.strip():
            raise ValueError("metric 不能为空")
        if not self.unit.strip():
            raise ValueError("unit 不能为空")


# ---------------------------------------------------------------------------
# 存储值对象（F-DATA-07、ADR-0012）
# ---------------------------------------------------------------------------

_ASCII_PATH_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-/")


@dataclass(frozen=True, slots=True)
class ObjectRef:
    """非结构化数据对象引用（不可变值对象）。

    对应 ADR-0012 中 objects 表的元数据字段：
    - sha256：内容摘要，用于完整性校验
    - mime_type：媒体类型
    - storage_path：相对数据目录的 ASCII 路径
    - size：字节数
    - created_at：落盘时间，UTC ISO 8601
    """

    sha256: str
    mime_type: str
    storage_path: str
    size: int
    created_at: str

    def __post_init__(self) -> None:
        """自校验：确保字段合法。"""
        errors: list[str] = []

        if not self.sha256.strip():
            errors.append("sha256 不能为空")
        elif len(self.sha256) != 64:
            errors.append(f"sha256 长度必须为 64，当前为 {len(self.sha256)}")

        if not self.mime_type.strip():
            errors.append("mime_type 不能为空")

        if not self.storage_path.strip():
            errors.append("storage_path 不能为空")
        elif not all(c in _ASCII_PATH_CHARS for c in self.storage_path):
            errors.append(f"storage_path 含非 ASCII 字符：{self.storage_path!r}")

        if self.size < 0:
            errors.append(f"size 不能为负：{self.size}")

        if not self.created_at.strip():
            errors.append("created_at 不能为空")

        if errors:
            raise ValueError(f"ObjectRef 校验失败：{'; '.join(errors)}")
