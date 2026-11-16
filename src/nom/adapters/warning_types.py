"""预警领域值对象（F-WARN-02）。

包含：
- 汇总值对象（SummaryRow, WarningSummary, SummaryBucket）
- 分类值对象（ClassificationRow, WarningClassification）
- 评估值对象（EvaluationMetrics, WarningEvaluation）

所有值对象均为不可变 dataclass（C-ARCH-03）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

__all__ = [
    "SummaryBucket",
    "SummaryRow",
    "WarningSummary",
    "ClassificationRow",
    "WarningClassification",
    "EvaluationMetrics",
    "WarningEvaluation",
]


# ---------------------------------------------------------------------------
# 汇总值对象
# ---------------------------------------------------------------------------


class SummaryBucket(StrEnum):
    """汇总时间桶。"""

    HOURLY = "hour"
    DAILY = "day"
    WEEKLY = "week"
    MONTHLY = "month"


@dataclass(frozen=True, slots=True)
class SummaryRow:
    """单行汇总结果。"""

    dimension: str
    bucket: str
    active_count: int = 0
    acknowledged_count: int = 0
    resolved_count: int = 0
    total_count: int = 0


@dataclass(frozen=True, slots=True)
class WarningSummary:
    """预警汇总结果（不可变）。"""

    generated_at: datetime
    bucket: SummaryBucket
    dimension: str
    rows: tuple[SummaryRow, ...] = ()

    @classmethod
    def empty(cls, now: datetime, bucket: SummaryBucket, dimension: str) -> WarningSummary:
        """构造空汇总；时间由调用方经 ``Clock`` 注入（C-ARCH-04）。"""
        return cls(
            generated_at=now,
            bucket=bucket,
            dimension=dimension,
            rows=(),
        )


# ---------------------------------------------------------------------------
# 分类值对象
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ClassificationRow:
    """单行分类结果。"""

    category: str
    category_value: str
    count: int = 0
    active_count: int = 0
    percentage: float = 0.0


@dataclass(frozen=True, slots=True)
class WarningClassification:
    """预警分类结果（不可变）。"""

    generated_at: datetime
    category_by: str  # severity / type / status
    rows: tuple[ClassificationRow, ...] = ()

    @classmethod
    def empty(cls, now: datetime, category_by: str) -> WarningClassification:
        """构造空分类；时间由调用方经 ``Clock`` 注入（C-ARCH-04）。"""
        return cls(
            generated_at=now,
            category_by=category_by,
            rows=(),
        )


# ---------------------------------------------------------------------------
# 评估值对象
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EvaluationMetrics:
    """评估指标（不可变）。

    所有指标取值范围 [0.0, 1.0]；无数据时返回 0.0。
    """

    accuracy: float = 0.0
    false_positive_rate: float = 0.0
    false_negative_rate: float = 0.0
    total_warnings: int = 0
    resolved_count: int = 0
    valid_resolutions: int = 0
    false_positives: int = 0
    false_negatives: int = 0

    @property
    def precision(self) -> float:
        """精确率 = TP / (TP + FP)。"""
        tp = self.valid_resolutions
        if tp + self.false_positives == 0:
            return 0.0
        return tp / (tp + self.false_positives)

    @property
    def recall(self) -> float:
        """召回率 = TP / (TP + FN)。"""
        tp = self.valid_resolutions
        if tp + self.false_negatives == 0:
            return 0.0
        return tp / (tp + self.false_negatives)


@dataclass(frozen=True, slots=True)
class WarningEvaluation:
    """预警评估结果（不可变）。"""

    generated_at: datetime
    period_start: datetime | None = None
    period_end: datetime | None = None
    metrics: EvaluationMetrics = field(default_factory=EvaluationMetrics)
    rule_version: str | None = None
    model_version: str | None = None

    @classmethod
    def empty(cls, now: datetime) -> WarningEvaluation:
        """构造空评估；时间由调用方经 ``Clock`` 注入（C-ARCH-04）。"""
        return cls(generated_at=now)
