"""领域层：FMEA 库与感知终端配置（F-FMEA-01、GB/T 46129 6.1.1.1）。

FMEA 条目来自 YAML 数据，**禁止代码字面量**（C-DOM-03/05/09）；
新增故障模式只能加数据，不能改本层代码（C-DOM-09）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

__all__ = [
    "FmeaStatus",
    "SensorMapping",
    "FmeaEntry",
    "FmeaRepository",
    "FmeaConfigError",
]

_ASCII_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_-]{0,31}$")


class FmeaStatus(StrEnum):
    """FMEA 条目状态。只有 approved 可参与判定。"""

    DRAFT = "draft"
    APPROVED = "approved"


@dataclass(frozen=True, slots=True)
class SensorMapping:
    """感知终端配置建议：某故障模式对应的测点配置。"""

    metric: str
    unit: str
    sampling_seconds: int
    range_min: float
    range_max: float
    description: str = ""

    def __post_init__(self) -> None:
        if not self.metric.strip():
            raise ValueError("metric 不能为空")
        if not self.unit.strip():
            raise ValueError("unit 不能为空")
        if self.sampling_seconds <= 0:
            raise ValueError("sampling_seconds 必须 > 0")
        if self.range_min >= self.range_max:
            raise ValueError(f"range_min({self.range_min}) 必须 < range_max({self.range_max})")


@dataclass(frozen=True, slots=True)
class FmeaEntry:
    """FMEA 条目（不可变值对象）。

    字段与 ADR-0009 决策一致：code、equipment_type、failure_mode、
    failure_cause、failure_effect、detection_method、sensor_mapping、
    severity、occurrence、detection、status。
    """

    code: str
    equipment_type: str
    failure_mode: str
    failure_cause: str
    failure_effect: str
    detection_method: str
    sensor_mapping: tuple[SensorMapping, ...]
    severity: int
    occurrence: int
    detection: int
    status: FmeaStatus
    content_sha256: str
    version: str = "1.0.0"
    fault_mode_codes: tuple[str, ...] = ()
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.code:
            raise ValueError("code 不能为空")
        if not _ASCII_CODE_RE.match(self.code):
            raise ValueError(f"code 必须是 ASCII 大写字母/数字/下划线: {self.code!r}")
        if not self.equipment_type.strip():
            raise ValueError("equipment_type 不能为空")
        if not self.failure_mode.strip():
            raise ValueError("failure_mode 不能为空")
        if not self.failure_cause.strip():
            raise ValueError("failure_cause 不能为空")
        if not self.failure_effect.strip():
            raise ValueError("failure_effect 不能为空")
        if not self.detection_method.strip():
            raise ValueError("detection_method 不能为空")
        if not 1 <= self.severity <= 10:
            raise ValueError("severity 必须在 1..10")
        if not 1 <= self.occurrence <= 10:
            raise ValueError("occurrence 必须在 1..10")
        if not 1 <= self.detection <= 10:
            raise ValueError("detection 必须在 1..10")

    def is_approved(self) -> bool:
        """是否为已批准条目（可参与判定）。"""
        return self.status == FmeaStatus.APPROVED

    def rpn(self) -> int:
        """风险优先数 RPN = S × O × D。"""
        return self.severity * self.occurrence * self.detection


class FmeaConfigError(ValueError):
    """FMEA 配置非法；启动与校验脚本都必须因此失败。"""


@runtime_checkable
class FmeaRepository(Protocol):
    """FMEA 条目仓储端口（只读）。"""

    def get_by_code(self, code: str) -> FmeaEntry | None:
        """按 code 查询条目，未找到返回 None。"""

    def get_by_equipment_type(self, equipment_type: str) -> tuple[FmeaEntry, ...]:
        """查询适用于某设备类型的所有条目（仅返回 approved）。"""

    def get_all_approved(self) -> tuple[FmeaEntry, ...]:
        """返回所有已批准条目。"""

    def get_all_draft(self) -> tuple[FmeaEntry, ...]:
        """返回所有草稿条目（只读展示）。"""

    def size(self) -> int:
        """目录大小。"""
