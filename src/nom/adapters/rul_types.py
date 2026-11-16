"""RUL 值对象（F-RUL-01、TBD-18）。

从 ``rul_predictor`` 拆出，保证单文件 ≤400 行（C-ARCH-03）。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

__all__ = ["RulStatus", "RulEstimate"]


class RulStatus(StrEnum):
    """RUL 状态三态。"""

    ESTIMATED = "estimated"
    UNCERTAIN = "uncertain"
    INSUFFICIENT = "insufficient"


@dataclass(frozen=True, slots=True)
class RulEstimate:
    """RUL 估计（不可变，F-RUL-01、6.4.4）。

    不确定度量化字段：
    - uncertainty_interval: Bootstrap 置信区间
    - confidence_level: 置信水平（默认 0.95）
    - prediction_interval: 预测区间（含残差）
    - residual_std: 残差标准差
    - effective_samples: 有效样本量
    """

    point_estimate: float | None  # 小时
    lower_bound: float | None  # 小时
    upper_bound: float | None  # 小时
    status: RulStatus
    confidence: float  # R² 拟合优度
    degradation: float | None = None
    method: str = "insufficient"
    # 不确定度量化（F-RUL-01）
    uncertainty_interval: tuple[float, float] | None = None
    confidence_level: float = 0.95
    prediction_interval: tuple[float, float] | None = None
    residual_std: float | None = None
    effective_samples: int = 0

    def is_estimated(self) -> bool:
        return self.status == RulStatus.ESTIMATED

    def is_uncertain(self) -> bool:
        return self.status == RulStatus.UNCERTAIN

    def is_insufficient(self) -> bool:
        return self.status == RulStatus.INSUFFICIENT

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "point_estimate": self.point_estimate,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "status": self.status.value,
            "confidence": self.confidence,
            "degradation": self.degradation,
            "method": self.method,
            "uncertainty_interval": self.uncertainty_interval,
            "confidence_level": self.confidence_level,
            "prediction_interval": self.prediction_interval,
            "residual_std": self.residual_std,
            "effective_samples": self.effective_samples,
        }
