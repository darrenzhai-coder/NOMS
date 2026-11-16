"""领域层：RUL 剩余寿命预测不确定度量化（F-RUL-01、GB/T 46129—2025 6.4.4）。

RUL 估计值对象 + 不确定度量化方法枚举 + 有效性评估函数。
无 run-to-failure 数据时返回"不可估计"（AC-RUL-01）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from nom.domain.quality import QualityGrade

__all__ = ["RulMethod", "RulEstimate", "evaluate_rul_effectiveness"]


class RulMethod(StrEnum):
    """RUL 不确定度量化方法。"""

    BOOTSTRAP_CI = "bootstrap_ci"
    BAYESIAN = "bayesian"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class RulEstimate:
    """RUL 估计（不可变，F-RUL-01、6.4.4）。

    字段说明：
    - value_hours: 点估计值（小时），不可估计时为 None
    - confidence_lower: 置信区间下限（小时）
    - confidence_upper: 置信区间上限（小时）
    - uncertainty_method: 不确定度量化方法
    - data_quality: 数据质量等级
    - is_reliable: 是否可靠（无 run-to-failure 数据时为 False）
    - effective_at: 估计生效时间
    - expires_at: 估计过期时间
    """

    value_hours: float | None
    confidence_lower: float | None
    confidence_upper: float | None
    uncertainty_method: RulMethod
    data_quality: QualityGrade
    is_reliable: bool
    effective_at: datetime
    expires_at: datetime

    def is_estimated(self) -> bool:
        """是否已估计（非 None 且可靠）。"""
        return self.is_reliable and self.value_hours is not None

    def is_insufficient(self) -> bool:
        """是否数据不足（不可估计）。"""
        return not self.is_reliable and self.value_hours is None

    def interval_width(self) -> float | None:
        """返回置信区间宽度，不可用时返回 None。"""
        if self.confidence_lower is None or self.confidence_upper is None:
            return None
        return self.confidence_upper - self.confidence_lower


@dataclass(frozen=True, slots=True)
class RulEffectivenessResult:
    """RUL 有效性评估结果。"""

    interval_coverage: float
    mean_absolute_error: float
    root_mean_squared_error: float
    bias: float
    mean_interval_width: float
    sample_count: int


def evaluate_rul_effectiveness(
    predictions: tuple[tuple[float, float, float], ...],
    actuals: tuple[float, ...],
) -> RulEffectivenessResult:
    """评估 RUL 预测有效性（F-RUL-01、6.4.4）。

    Args:
        predictions: 预测序列，每个元素为 (point, lower, upper)。
        actuals: 实际 RUL 序列。

    Returns:
        有效性指标字典。
    """
    n = min(len(predictions), len(actuals))
    if n == 0:
        return RulEffectivenessResult(
            interval_coverage=0.0,
            mean_absolute_error=float("inf"),
            root_mean_squared_error=float("inf"),
            bias=float("inf"),
            mean_interval_width=float("inf"),
            sample_count=0,
        )

    coverage = 0
    abs_errors: list[float] = []
    sq_errors: list[float] = []
    interval_widths: list[float] = []

    for i in range(n):
        point, lower, upper = predictions[i]
        actual = actuals[i]
        if lower <= actual <= upper:
            coverage += 1
        abs_errors.append(abs(point - actual))
        sq_errors.append((point - actual) ** 2)
        interval_widths.append(upper - lower)

    mae = sum(abs_errors) / n if abs_errors else float("inf")
    rmse = (sum(sq_errors) / n) ** 0.5 if sq_errors else float("inf")
    bias = (
        sum(
            point - actual
            for (point, _, _), actual in zip(predictions[:n], actuals[:n], strict=False)
        )
        / n
    )
    mean_width = sum(interval_widths) / n if interval_widths else float("inf")

    return RulEffectivenessResult(
        interval_coverage=coverage / n,
        mean_absolute_error=mae,
        root_mean_squared_error=rmse,
        bias=bias,
        mean_interval_width=mean_width,
        sample_count=n,
    )
