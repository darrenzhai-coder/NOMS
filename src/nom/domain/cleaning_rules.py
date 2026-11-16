"""领域层：数据清洗规则（F-EQ-03、C-DOM-03/05/09）。

感知数据处理须满足数据自检、数据清洗及数据存储要求（GB/T 46129—2025 6.1.3.1）。
本模块定义清洗规则值对象与纯校验函数：

- 归一化规则：min-max、z-score、robust
- 异常值检测规则：IQR、z-score、modified-zscore
- 质量门规则：范围检查、跳变率限制、平直卡死检测

所有规则、阈值、系数一律来自 YAML 配置，禁止代码字面量（C-DOM-03/05/09）。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

__all__ = [
    "NormalizationMethod",
    "OutlierDetectionMethod",
    "QualityGateMethod",
    "NormalizationRule",
    "OutlierDetectionRule",
    "QualityGateRule",
    "CleaningRules",
    "validate_cleaning_rules",
]


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------


class NormalizationMethod(StrEnum):
    """归一化方法。"""

    MIN_MAX = "min_max"
    ZSCORE = "zscore"
    ROBUST = "robust"
    NONE = "none"


class OutlierDetectionMethod(StrEnum):
    """异常值检测方法。"""

    IQR = "iqr"
    ZSCORE = "zscore"
    MODIFIED_ZSCORE = "modified_zscore"
    NONE = "none"


class QualityGateMethod(StrEnum):
    """质量门检测方法（F-EQ-03）。"""

    RANGE = "range"
    JUMP_RATE = "jump_rate"
    FLATLINE = "flatline"
    NONE = "none"


# ---------------------------------------------------------------------------
# 值对象：归一化规则
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NormalizationRule:
    """单测点归一化规则。

    参数约束：
    - min_max：range_min < range_max
    - zscore：window_size >= 10
    - robust：window_size >= 10，iqr_multiplier > 0
    """

    metric: str
    method: NormalizationMethod
    range_min: float = 0.0
    range_max: float = 1.0
    window_size: int = 100
    iqr_multiplier: float = 1.5

    def __post_init__(self) -> None:
        errors: list[str] = []

        if not self.metric.strip():
            errors.append("metric 不能为空")

        if self.method == NormalizationMethod.MIN_MAX:
            if self.range_min >= self.range_max:
                errors.append(
                    f"min_max: range_min({self.range_min}) 必须 < range_max({self.range_max})"
                )

        elif self.method == NormalizationMethod.ZSCORE:
            if self.window_size < 10:
                errors.append(f"zscore: window_size({self.window_size}) 必须 >= 10")

        elif self.method == NormalizationMethod.ROBUST:
            if self.window_size < 10:
                errors.append(f"robust: window_size({self.window_size}) 必须 >= 10")
            if self.iqr_multiplier <= 0:
                errors.append(f"robust: iqr_multiplier({self.iqr_multiplier}) 必须 > 0")

        if errors:
            raise ValueError(f"NormalizationRule({self.metric}): {'; '.join(errors)}")


# ---------------------------------------------------------------------------
# 值对象：异常值检测规则
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OutlierDetectionRule:
    """单测点异常值检测规则。

    参数约束：
    - iqr：multiplier > 0
    - zscore：threshold > 0
    - modified_zscore：threshold > 0，window_size >= 10
    """

    metric: str
    method: OutlierDetectionMethod
    multiplier: float = 1.5
    threshold: float = 3.0
    window_size: int = 100

    def __post_init__(self) -> None:
        errors: list[str] = []

        if not self.metric.strip():
            errors.append("metric 不能为空")

        if self.method == OutlierDetectionMethod.IQR:
            if self.multiplier <= 0:
                errors.append(f"iqr: multiplier({self.multiplier}) 必须 > 0")

        elif self.method == OutlierDetectionMethod.ZSCORE:
            if self.threshold <= 0:
                errors.append(f"zscore: threshold({self.threshold}) 必须 > 0")

        elif self.method == OutlierDetectionMethod.MODIFIED_ZSCORE:
            if self.threshold <= 0:
                errors.append(f"modified_zscore: threshold({self.threshold}) 必须 > 0")
            if self.window_size < 10:
                errors.append(f"modified_zscore: window_size({self.window_size}) 必须 >= 10")

        if errors:
            raise ValueError(f"OutlierDetectionRule({self.metric}): {'; '.join(errors)}")


# ---------------------------------------------------------------------------
# 值对象：质量门规则
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class QualityGateRule:
    """单测点质量门规则（F-EQ-03）。

    参数约束：
    - range：range_min < range_max
    - jump_rate：threshold ∈ (0, 1]
    - flatline：min_consecutive > 1
    """

    metric: str
    method: QualityGateMethod
    range_min: float = 0.0
    range_max: float = 100.0
    threshold: float = 0.25
    min_consecutive: int = 10

    def __post_init__(self) -> None:
        errors: list[str] = []

        if not self.metric.strip():
            errors.append("metric 不能为空")

        if self.method == QualityGateMethod.RANGE:
            if self.range_min >= self.range_max:
                errors.append(
                    f"range: range_min({self.range_min}) 必须 < range_max({self.range_max})"
                )

        elif self.method == QualityGateMethod.JUMP_RATE:
            if not (0 < self.threshold <= 1):
                errors.append(f"jump_rate: threshold({self.threshold}) 必须 ∈ (0, 1]")

        elif self.method == QualityGateMethod.FLATLINE:
            if self.min_consecutive <= 1:
                errors.append(f"flatline: min_consecutive({self.min_consecutive}) 必须 > 1")

        if errors:
            raise ValueError(f"QualityGateRule({self.metric}): {'; '.join(errors)}")


# ---------------------------------------------------------------------------
# 值对象：清洗规则聚合
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CleaningRules:
    """清洗规则聚合根（不可变）。

    同一 metric 可同时有归一化、异常值检测与质量门规则。
    """

    version: str
    normalization: tuple[NormalizationRule, ...]
    outlier_detection: tuple[OutlierDetectionRule, ...]
    quality_gate: tuple[QualityGateRule, ...] = ()

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValueError("清洗规则版本号不能为空")

        # 检查 metric 重复
        norm_metrics = [r.metric for r in self.normalization]
        if len(set(norm_metrics)) != len(norm_metrics):
            raise ValueError("归一化规则存在重复 metric")

        outlier_metrics = [r.metric for r in self.outlier_detection]
        if len(set(outlier_metrics)) != len(outlier_metrics):
            raise ValueError("异常值检测规则存在重复 metric")

        # 质量门允许同一 metric 多个规则（不同方法），例如 vibration_rms 可同时有
        # range / jump_rate / flatline 三条规则（GB/T 46129 6.1.3.1）
        # 仅检查 (metric, method) 组合重复
        quality_keys = [(r.metric, r.method) for r in self.quality_gate]
        if len(set(quality_keys)) != len(quality_keys):
            raise ValueError("质量门规则存在重复 (metric, method) 组合")

    def normalization_for(self, metric: str) -> NormalizationRule | None:
        """按 metric 查询归一化规则。"""
        for rule in self.normalization:
            if rule.metric == metric:
                return rule
        return None

    def outlier_detection_for(self, metric: str) -> OutlierDetectionRule | None:
        """按 metric 查询异常值检测规则。"""
        for rule in self.outlier_detection:
            if rule.metric == metric:
                return rule
        return None

    def quality_gate_for(self, metric: str) -> QualityGateRule | None:
        """按 metric 查询质量门规则。"""
        for rule in self.quality_gate:
            if rule.metric == metric:
                return rule
        return None


# ---------------------------------------------------------------------------
# 纯函数校验器
# ---------------------------------------------------------------------------


def validate_cleaning_rules(rules: CleaningRules) -> tuple[str, ...]:
    """校验清洗规则：返回问题列表（空元组表示通过）。

    纯函数；不依赖 I/O。
    """
    issues: list[str] = []

    if not rules.version.strip():
        issues.append("version: 版本号不能为空")

    for rule in rules.normalization:
        if not rule.metric.strip():
            issues.append("normalization: metric 不能为空")
        if rule.method == NormalizationMethod.MIN_MAX:
            if rule.range_min >= rule.range_max:
                issues.append(
                    f"normalization({rule.metric}): range_min({rule.range_min}) 必须 < range_max({rule.range_max})"
                )

    for rule in rules.outlier_detection:
        if not rule.metric.strip():
            issues.append("outlier_detection: metric 不能为空")
        if rule.method == OutlierDetectionMethod.IQR:
            if rule.multiplier <= 0:
                issues.append(f"outlier_detection({rule.metric}): multiplier 必须 > 0")

    return tuple(issues)
