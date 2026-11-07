"""领域层：仿真场景值对象 & 退化函数接口（F-DATA-01、M1-05）。

本模块定义仿真场景规格（ScenarioSpec）、测点规格（SensorSpec）、
退化函数接口（DegradationFunction）与五种退化函数实现（DegradationKind）。

所有退化函数系数来自 YAML 配置，**禁止代码字面量**（C-DOM-03/05/09）；
RANDOM_WALK 使用固定种子保证可复现，禁止全局 random 实例（C-ARCH-04）。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

__all__ = [
    "ScenarioKind",
    "Metric",
    "SensorSpec",
    "ScenarioSpec",
    "DegradationFunction",
    "DegradationKind",
]


# ---------------------------------------------------------------------------
# 枚举：场景类型
# ---------------------------------------------------------------------------

class ScenarioKind(StrEnum):
    """仿真场景类型。"""

    NORMAL = "normal"
    GRADUAL = "gradual"
    ABRUPT = "abrupt"
    COMMON_CAUSE = "common_cause"


# ---------------------------------------------------------------------------
# 枚举：指标类型（与文档 §4.4 数据字典 7 个指标一一对应）
# ---------------------------------------------------------------------------

class Metric(StrEnum):
    """监测指标类型（数据字典 §4.4）。"""

    VIBRATION_RMS = "vibration_rms"
    TEMPERATURE = "temperature"
    PRESSURE = "pressure"
    FLOW = "flow"
    CURRENT = "current"
    VOLTAGE = "voltage"
    NOISE = "noise"

    def unit(self) -> str:
        """返回指标单位。"""
        return _METRIC_UNITS[self]

    def range_min(self) -> float:
        """返回量程下限。"""
        return _METRIC_RANGES_MIN[self]

    def range_max(self) -> float:
        """返回量程上限。"""
        return _METRIC_RANGES_MAX[self]


_METRIC_UNITS: dict[Metric, str] = {
    Metric.VIBRATION_RMS: "mm/s RMS",
    Metric.TEMPERATURE: "℃",
    Metric.PRESSURE: "MPa",
    Metric.FLOW: "m\u00b3/h",
    Metric.CURRENT: "A",
    Metric.VOLTAGE: "V",
    Metric.NOISE: "dB(A)",
}

_METRIC_RANGES_MIN: dict[Metric, float] = {
    Metric.VIBRATION_RMS: 0.0,
    Metric.TEMPERATURE: -20.0,
    Metric.PRESSURE: 0.0,
    Metric.FLOW: 0.0,
    Metric.CURRENT: 0.0,
    Metric.VOLTAGE: 0.0,
    Metric.NOISE: 0.0,
}

_METRIC_RANGES_MAX: dict[Metric, float] = {
    Metric.VIBRATION_RMS: 50.0,
    Metric.TEMPERATURE: 200.0,
    Metric.PRESSURE: 25.0,
    Metric.FLOW: 10000.0,
    Metric.CURRENT: 2000.0,
    Metric.VOLTAGE: 15000.0,
    Metric.NOISE: 130.0,
}


# ---------------------------------------------------------------------------
# 值对象：测点规格
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class SensorSpec:
    """测点规格（不可变）。

    由 ``from_metric`` 从 ``Metric`` 自动填入量程与单位，
    退化函数系数来自 ScenarioSpec.params，**禁止代码字面量**。
    ``baseline`` 为正常基线，必须由场景 YAML 显式声明，不得用代码量程中点。
    """

    metric: Metric
    unit: str
    range_min: float
    range_max: float
    sampling_interval_seconds: int
    noise_amplitude: float
    noise_seed: int
    baseline: float | None = None

    def __post_init__(self) -> None:
        if self.range_min >= self.range_max:
            raise ValueError(
                f"range_min({self.range_min}) 必须 < range_max({self.range_max})"
            )
        if self.sampling_interval_seconds <= 0:
            raise ValueError("sampling_interval_seconds 必须 > 0")
        if self.noise_amplitude < 0:
            raise ValueError("noise_amplitude 必须 ≥ 0")
        if self.baseline is not None and not (
            self.range_min <= self.baseline <= self.range_max
        ):
            raise ValueError(
                f"baseline({self.baseline}) 必须在量程 "
                f"[{self.range_min}, {self.range_max}] 内"
            )

    @staticmethod
    def from_metric(
        metric: Metric,
        *,
        sampling_interval_seconds: int,
        noise_amplitude: float,
        noise_seed: int,
        baseline: float | None = None,
    ) -> SensorSpec:
        """从 ``Metric`` 自动填入量程与单位构造测点规格。

        Args:
            metric: 指标类型，量程与单位由此自动派生。
            sampling_interval_seconds: 采样间隔（秒），必须 > 0。
            noise_amplitude: 噪声幅度，必须 ≥ 0。
            noise_seed: 固定随机种子，保证噪声可复现。
            baseline: 正常基线；生成器要求非空，必须来自场景 YAML。
        """
        return SensorSpec(
            metric=metric,
            unit=metric.unit(),
            range_min=metric.range_min(),
            range_max=metric.range_max(),
            sampling_interval_seconds=sampling_interval_seconds,
            noise_amplitude=noise_amplitude,
            noise_seed=noise_seed,
            baseline=baseline,
        )


# ---------------------------------------------------------------------------
# 值对象：仿真场景规格
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ScenarioSpec:
    """仿真场景规格（不可变）。

    校验：
    - sensors 至少 1 个
    - duration_seconds > 0
    - GRADUAL/ABRUPT 场景 fault_mode_code 必填
    - NORMAL 场景 fault_mode_code 必须为 None
    """

    id: str
    kind: ScenarioKind
    name_zh: str
    description: str
    equipment_model: str
    duration_seconds: int
    fault_mode_code: str | None
    sensors: tuple[SensorSpec, ...]
    params: dict[str, float]

    def __post_init__(self) -> None:
        if len(self.sensors) == 0:
            raise ValueError("sensors 至少需要 1 个")
        if self.duration_seconds <= 0:
            raise ValueError("duration_seconds 必须 > 0")
        if self.kind in (ScenarioKind.GRADUAL, ScenarioKind.ABRUPT):
            if not self.fault_mode_code:
                raise ValueError(
                    f"{self.kind.value} 场景必须指定 fault_mode_code"
                )
        elif self.kind == ScenarioKind.NORMAL and self.fault_mode_code is not None:
            raise ValueError("NORMAL 场景不能指定 fault_mode_code")


# ---------------------------------------------------------------------------
# 接口：退化函数
# ---------------------------------------------------------------------------

@runtime_checkable
class DegradationFunction(Protocol):
    """退化函数接口。

    将时间映射到归一化退化度 [0, 1]：
    - 0 = 全新
    - 1 = 失效

    负时间返回 0；超过失效阈值返回 1。
    """

    def evaluate(self, t_seconds: float, params: dict[str, float]) -> float:
        ...


# ---------------------------------------------------------------------------
# 退化函数实现（纯函数 / 固定种子可复现）
# ---------------------------------------------------------------------------

class _LinearDegradation:
    """LINEAR: f(t) = min(1, t / T), T = params["timescale"]。"""

    def evaluate(self, t_seconds: float, params: dict[str, float]) -> float:
        if t_seconds <= 0:
            return 0.0
        t = params["timescale"]
        if t <= 0:
            raise ValueError("timescale 必须 > 0")
        return min(1.0, t_seconds / t)


class _ExponentialDegradation:
    """EXPONENTIAL: f(t) = 1 - exp(-t / T), T = params["timescale"]。"""

    def evaluate(self, t_seconds: float, params: dict[str, float]) -> float:
        if t_seconds <= 0:
            return 0.0
        t = params["timescale"]
        if t <= 0:
            raise ValueError("timescale 必须 > 0")
        return 1.0 - math.exp(-t_seconds / t)


class _LogisticDegradation:
    """LOGISTIC: f(t) = 1 / (1 + exp(-(t - T) / k))。"""

    def evaluate(self, t_seconds: float, params: dict[str, float]) -> float:
        if t_seconds <= 0:
            return 0.0
        t = params["inflection"]
        k = params["steepness"]
        if k <= 0:
            raise ValueError("steepness 必须 > 0")
        return 1.0 / (1.0 + math.exp(-(t_seconds - t) / k))


class _StepDegradation:
    """STEP: f(t) = 1 if t >= T else 0, T = params["step_at"]。"""

    def evaluate(self, t_seconds: float, params: dict[str, float]) -> float:
        if t_seconds <= 0:
            return 0.0
        t = params["step_at"]
        return 1.0 if t_seconds >= t else 0.0


class _RandomWalkDegradation:
    """RANDOM_WALK: f(t) = clamp(0, 1, prev + N(0, sigma))。

    使用 ``random.Random(seed)`` 保证可复现，
    禁止全局 random 实例（C-ARCH-04）。
    RNG 在首次 evaluate(t>0) 时按 params 懒初始化。
    """

    def __init__(self) -> None:
        self._rng: random.Random | None = None
        self._prev: float = 0.0
        self._sigma: float = 0.0

    def evaluate(self, t_seconds: float, params: dict[str, float]) -> float:
        if t_seconds <= 0:
            return 0.0
        if self._rng is None:
            seed = int(params["seed"])
            self._sigma = params["sigma"]
            self._rng = random.Random(seed)
        step = self._rng.gauss(0.0, self._sigma)
        self._prev = max(0.0, min(1.0, self._prev + step))
        return self._prev


# ---------------------------------------------------------------------------
# 枚举：退化函数类型 + 解析
# ---------------------------------------------------------------------------

class DegradationKind(StrEnum):
    """退化函数类型。"""

    LINEAR = "linear"
    EXPONENTIAL = "exponential"
    LOGISTIC = "logistic"
    STEP = "step"
    RANDOM_WALK = "random_walk"

    def resolve(self) -> DegradationFunction:
        """返回对应退化函数实现。

        返回的函数为纯函数（RANDOM_WALK 状态由固定种子保证可复现），
        系数由调用方通过 ``evaluate(t, params)`` 传入。
        """
        if self == DegradationKind.LINEAR:
            return _LinearDegradation()
        if self == DegradationKind.EXPONENTIAL:
            return _ExponentialDegradation()
        if self == DegradationKind.LOGISTIC:
            return _LogisticDegradation()
        if self == DegradationKind.STEP:
            return _StepDegradation()
        if self == DegradationKind.RANDOM_WALK:
            return _RandomWalkDegradation()
        # 枚举穷尽，不会到达此处
        raise ValueError(f"未知退化函数类型: {self.value}")