"""诊断增强器值对象（F-DIAG-01）。

从 ``diagnosis_enhancer`` 拆出，保证单文件 ≤400 行（C-ARCH-03）。
所有类型均为不可变 dataclass 或 Protocol，禁止裸 dict。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

__all__ = [
    "SensorMapping",
    "FaultLocation",
    "FaultSeverityLevel",
    "FaultSeverity",
    "FaultReason",
    "PhysicalModel",
]


@dataclass(frozen=True, slots=True)
class SensorMapping:
    """传感器到设备部件的映射。

    单一数据源（C-DOM-02）：所有字段来自 YAML 数据。
    """

    sensor_id: str
    component: str
    subsystem: str
    location: str
    metric_type: str
    unit: str
    normal_range_min: float
    normal_range_max: float

    def __post_init__(self) -> None:
        if not self.sensor_id:
            raise ValueError("sensor_id 不能为空")
        if not self.component:
            raise ValueError("component 不能为空")
        if self.normal_range_min > self.normal_range_max:
            raise ValueError(
                f"normal_range_min({self.normal_range_min}) "
                f"> normal_range_max({self.normal_range_max})"
            )


@dataclass(frozen=True, slots=True)
class FaultLocation:
    """故障定位结果。

    包含设备部件、子系统、物理位置信息。
    """

    component: str
    subsystem: str
    location: str
    sensor_id: str
    confidence: float  # [0, 1]

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence 必须在 [0, 1] 范围内")


class FaultSeverityLevel(str):
    """故障严重程度等级。"""

    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    INFO = "info"


@dataclass(frozen=True, slots=True)
class FaultSeverity:
    """故障程度量化结果。

    基于健康分退化程度计算。
    """

    level: FaultSeverityLevel
    degradation: float  # 退化程度 [0, 1]
    severity_score: float  # 严重程度分数 [0, 100]
    remaining_life_percent: float  # 剩余寿命百分比 [0, 100]
    description: str

    def __post_init__(self) -> None:
        if not (0.0 <= self.degradation <= 1.0):
            raise ValueError("degradation 必须在 [0, 1] 范围内")
        if not (0.0 <= self.severity_score <= 100.0):
            raise ValueError("severity_score 必须在 [0, 100] 范围内")
        if not (0.0 <= self.remaining_life_percent <= 100.0):
            raise ValueError("remaining_life_percent 必须在 [0, 100] 范围内")


@dataclass(frozen=True, slots=True)
class FaultReason:
    """故障原因推理结果。

    包含主要原因、次要原因、置信度、建议处置。
    """

    primary_cause: str
    secondary_causes: tuple[str, ...]
    confidence: float
    suggested_actions: tuple[str, ...]
    fault_mode_code: str
    kb_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence 必须在 [0, 1] 范围内")
        if not self.primary_cause:
            raise ValueError("primary_cause 不能为空")


class PhysicalModel(Protocol):
    """物理/机理模型端口。

    预留接口，不实现具体模型（C-DOM-09）。
    实现方负责具体物理模型（热力学、流体力学、结构力学等）。
    """

    @property
    def model_id(self) -> str:
        """模型标识。"""
        ...

    @property
    def model_type(self) -> str:
        """模型类型（thermal/fluid/structural/vibration）。"""
        ...

    @property
    def version(self) -> str:
        """模型版本。"""
        ...

    def validate(self, inputs: dict[str, float]) -> bool:
        """验证输入参数是否在有效范围内。"""
        ...

    def predict(self, inputs: dict[str, float]) -> dict[str, float]:
        """执行物理模型预测。"""
        ...

    def explain(self, inputs: dict[str, float]) -> str:
        """生成模型解释。"""
        ...
