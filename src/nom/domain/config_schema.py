"""领域层：阈值/权重/系数配置 schema 与校验（C-DOM-05）。

所有规则、阈值、系数、权重一律来自 YAML 配置，禁止代码字面量（C-DOM-03/05/09）。
本模块定义配置值对象与纯函数校验器，供 M1-03 规则引擎与 M2 检测/健康/RUL 引用。

设计约束：
- 所有值对象为不可变 dataclass（frozen=True, slots=True）
- __post_init__ 自校验，失败抛 ValueError
- 校验函数为纯函数，返回问题列表（空 = 通过）
- 不依赖 Pydantic（fastapi 隐式依赖，违反 C-ARCH-01）
"""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = [
    "ConfidenceThresholds",
    "HealthWeights",
    "QualityGateThresholds",
    "AnalysisParams",
    "DiagnosisConfig",
    "DomainConfig",
    "ThresholdConfig",
    "validate_domain_config",
]


# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

_FLOAT_TOLERANCE = 1e-9
"""浮点比较容差。"""

_WEIGHT_SUM_TOLERANCE = 0.001
"""权重之和容差（按设计文档要求 ±0.001）。"""


# ---------------------------------------------------------------------------
# 值对象：置信度阈值
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ConfidenceThresholds:
    """置信度阈值：high 与 low 必须满足 0 ≤ low < high ≤ 1。"""

    high: float
    low: float

    def __post_init__(self) -> None:
        """自校验：确保 0 ≤ low < high ≤ 1。"""
        errors: list[str] = []
        if math.isnan(self.low) or math.isnan(self.high):
            errors.append("值不能为 NaN")
        if math.isinf(self.low) or math.isinf(self.high):
            errors.append("值不能为 Inf")
        if self.low < 0:
            errors.append("low 必须 ≥ 0")
        if self.high > 1:
            errors.append("high 必须 ≤ 1")
        if self.low >= self.high:
            errors.append(f"low({self.low}) 必须 < high({self.high})")
        if errors:
            raise ValueError(f"ConfidenceThresholds 校验失败: {'; '.join(errors)}")

    def __repr__(self) -> str:
        return f"ConfidenceThresholds(high={self.high}, low={self.low})"


# ---------------------------------------------------------------------------
# 值对象：健康权重
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HealthWeights:
    """健康评分权重：四项之和必须等于 100（允许 ±0.001 浮点误差），每项 ≥ 0。"""

    anomaly: float
    fault_prob: float
    life_consumed: float
    rul_low: float

    def __post_init__(self) -> None:
        """自校验：权重非负且之和 = 100。"""
        errors: list[str] = []

        # NaN / Inf 校验
        for name, val in (
            ("anomaly", self.anomaly),
            ("fault_prob", self.fault_prob),
            ("life_consumed", self.life_consumed),
            ("rul_low", self.rul_low),
        ):
            if math.isnan(val):
                errors.append(f"{name} 权重不能为 NaN")
            if math.isinf(val):
                errors.append(f"{name} 权重不能为 Inf")

        # 非负校验
        if self.anomaly < 0:
            errors.append("anomaly 权重必须 ≥ 0")
        if self.fault_prob < 0:
            errors.append("fault_prob 权重必须 ≥ 0")
        if self.life_consumed < 0:
            errors.append("life_consumed 权重必须 ≥ 0")
        if self.rul_low < 0:
            errors.append("rul_low 权重必须 ≥ 0")

        # 和为 100 校验（容差 ±0.001）
        total = self.anomaly + self.fault_prob + self.life_consumed + self.rul_low
        if abs(total - 100.0) > _WEIGHT_SUM_TOLERANCE:
            errors.append(f"权重之和({total:.6f}) 必须 = 100（容差 ±{_WEIGHT_SUM_TOLERANCE}）")

        if errors:
            raise ValueError(f"HealthWeights 校验失败: {'; '.join(errors)}")

    def __repr__(self) -> str:
        return (
            f"HealthWeights(anomaly={self.anomaly}, "
            f"fault_prob={self.fault_prob}, "
            f"life_consumed={self.life_consumed}, "
            f"rul_low={self.rul_low})"
        )


# ---------------------------------------------------------------------------
# 值对象：质量门控阈值
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class QualityGateThresholds:
    """质量门控阈值：jump_rate_limit ∈ [0, 1]，flatline_points > 1。"""

    jump_rate_limit: float
    flatline_points: int

    def __post_init__(self) -> None:
        """自校验：jump_rate_limit ∈ [0, 1]，flatline_points > 1。"""
        errors: list[str] = []

        if not (0 <= self.jump_rate_limit <= 1):
            errors.append(f"jump_rate_limit({self.jump_rate_limit}) 必须 ∈ [0, 1]")
        if self.flatline_points <= 1:
            errors.append(f"flatline_points({self.flatline_points}) 必须 > 1")

        if errors:
            raise ValueError(f"QualityGateThresholds 校验失败: {'; '.join(errors)}")

    def __repr__(self) -> str:
        return (
            f"QualityGateThresholds(jump_rate_limit={self.jump_rate_limit}, "
            f"flatline_points={self.flatline_points})"
        )


# ---------------------------------------------------------------------------
# 值对象：分析参数
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AnalysisParams:
    """分析参数：效率、年运行时长、电价、碳因子。"""

    target_efficiency: float
    annual_hours: int
    electricity_price: float
    carbon_factor: float

    def __post_init__(self) -> None:
        """自校验：效率 ∈ [0, 1]，其余 > 0。"""
        errors: list[str] = []

        if not (0 <= self.target_efficiency <= 1):
            errors.append(f"target_efficiency({self.target_efficiency}) 必须 ∈ [0, 1]")
        if self.annual_hours <= 0:
            errors.append(f"annual_hours({self.annual_hours}) 必须 > 0")
        if self.electricity_price <= 0:
            errors.append(f"electricity_price({self.electricity_price}) 必须 > 0")
        if self.carbon_factor <= 0:
            errors.append(f"carbon_factor({self.carbon_factor}) 必须 > 0")

        if errors:
            raise ValueError(f"AnalysisParams 校验失败: {'; '.join(errors)}")

    def __repr__(self) -> str:
        return (
            f"AnalysisParams(target_efficiency={self.target_efficiency}, "
            f"annual_hours={self.annual_hours}, "
            f"electricity_price={self.electricity_price}, "
            f"carbon_factor={self.carbon_factor})"
        )


# ---------------------------------------------------------------------------
# 值对象：诊断配置
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DiagnosisConfig:
    """诊断配置：置信度阈值、最小有效传感器数、健康权重。"""

    confidence: ConfidenceThresholds
    min_valid_sensors: int
    health_weights: HealthWeights

    def __post_init__(self) -> None:
        """自校验：min_valid_sensors > 0。"""
        errors: list[str] = []

        if self.min_valid_sensors <= 0:
            errors.append(f"min_valid_sensors({self.min_valid_sensors}) 必须 > 0")

        if errors:
            raise ValueError(f"DiagnosisConfig 校验失败: {'; '.join(errors)}")

    def __repr__(self) -> str:
        return (
            f"DiagnosisConfig(confidence={self.confidence}, "
            f"min_valid_sensors={self.min_valid_sensors}, "
            f"health_weights={self.health_weights})"
        )


@dataclass(frozen=True, slots=True)
class ThresholdConfig:
    """性能阈值配置（F-SYS-13）：stage_ms / api_p99_ms / db_write_tps 的 warning/critical。

    所有阈值均为可选；未冻结时为 None，表示「待业务方拍板」。
    """

    stage_ms_warning: float | None = None
    stage_ms_critical: float | None = None
    api_p99_ms_warning: float | None = None
    api_p99_ms_critical: float | None = None
    db_write_tps_warning: float | None = None
    db_write_tps_critical: float | None = None

    def __post_init__(self) -> None:
        errors: list[str] = []
        for name in ("stage_ms", "api_p99_ms", "db_write_tps"):
            warn_val = getattr(self, f"{name}_warning")
            crit_val = getattr(self, f"{name}_critical")
            if warn_val is None and crit_val is None:
                continue
            if warn_val is None or crit_val is None:
                errors.append(f"{name}: warning 与 critical 必须同时为 None 或同时为数值")
                continue
            if not (0 < warn_val < crit_val):
                errors.append(f"{name}: warning({warn_val}) 必须 > 0 且 < critical({crit_val})")
        if errors:
            raise ValueError(f"ThresholdConfig 校验失败: {'; '.join(errors)}")


# ---------------------------------------------------------------------------
# 值对象：领域配置（顶层聚合）
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DomainConfig:
    """领域层配置聚合根：diagnosis + quality_gate + analysis + performance。"""

    diagnosis: DiagnosisConfig
    quality_gate: QualityGateThresholds
    analysis: AnalysisParams
    performance: ThresholdConfig | None = None

    def __repr__(self) -> str:
        return (
            f"DomainConfig(diagnosis={self.diagnosis}, "
            f"quality_gate={self.quality_gate}, "
            f"analysis={self.analysis}, "
            f"performance={self.performance})"
        )


# ---------------------------------------------------------------------------
# 纯函数校验器
# ---------------------------------------------------------------------------


def validate_domain_config(cfg: DomainConfig) -> list[str]:
    """领域配置顶层校验：返回问题列表（空 = 通过）。

    每条问题格式："字段: 原因"
    本函数为纯函数，不产生副作用。
    """
    errors: list[str] = []

    # 诊断配置校验
    if cfg.diagnosis.min_valid_sensors <= 0:
        errors.append("diagnosis.min_valid_sensors: 必须 > 0")

    # 置信度阈值校验（已通过值对象自校验，此处做二次兜底）
    conf = cfg.diagnosis.confidence
    if conf.low < 0:
        errors.append("diagnosis.confidence.low: 必须 ≥ 0")
    if conf.high > 1:
        errors.append("diagnosis.confidence.high: 必须 ≤ 1")
    if conf.low >= conf.high:
        errors.append(f"diagnosis.confidence: low({conf.low}) 必须 < high({conf.high})")

    # 健康权重校验
    weights = cfg.diagnosis.health_weights
    if weights.anomaly < 0:
        errors.append("diagnosis.health_weights.anomaly: 必须 ≥ 0")
    if weights.fault_prob < 0:
        errors.append("diagnosis.health_weights.fault_prob: 必须 ≥ 0")
    if weights.life_consumed < 0:
        errors.append("diagnosis.health_weights.life_consumed: 必须 ≥ 0")
    if weights.rul_low < 0:
        errors.append("diagnosis.health_weights.rul_low: 必须 ≥ 0")
    total = weights.anomaly + weights.fault_prob + weights.life_consumed + weights.rul_low
    if abs(total - 100.0) > _WEIGHT_SUM_TOLERANCE:
        errors.append(f"diagnosis.health_weights: 权重之和({total:.6f}) 必须 = 100")

    # 质量门控校验
    qg = cfg.quality_gate
    if not (0 <= qg.jump_rate_limit <= 1):
        errors.append(f"quality_gate.jump_rate_limit: 必须 ∈ [0, 1]，当前值 {qg.jump_rate_limit}")
    if qg.flatline_points <= 1:
        errors.append(f"quality_gate.flatline_points: 必须 > 1，当前值 {qg.flatline_points}")

    # 分析参数校验
    ap = cfg.analysis
    if not (0 <= ap.target_efficiency <= 1):
        errors.append(f"analysis.target_efficiency: 必须 ∈ [0, 1]，当前值 {ap.target_efficiency}")
    if ap.annual_hours <= 0:
        errors.append(f"analysis.annual_hours: 必须 > 0，当前值 {ap.annual_hours}")
    if ap.electricity_price <= 0:
        errors.append(f"analysis.electricity_price: 必须 > 0，当前值 {ap.electricity_price}")
    if ap.carbon_factor <= 0:
        errors.append(f"analysis.carbon_factor: 必须 > 0，当前值 {ap.carbon_factor}")

    return errors
