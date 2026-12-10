"""领域层：质量门值对象（F-EQ-03、C-DATA-14）。

质量门检查算法在适配器实现；值对象留在领域层，避免应用层依赖适配器。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from nom.domain.quality import QualityGrade

__all__ = [
    "QualityCheckResult",
    "QualityIssue",
    "QualityReport",
]


class QualityIssue(StrEnum):
    """质量问题类型。"""

    MISSING = "missing"
    OUT_OF_RANGE = "out_of_range"
    JUMP = "jump"
    FLATLINE = "flatline"
    NON_MONOTONIC = "non_monotonic"
    UNIT_MISMATCH = "unit_mismatch"


@dataclass(frozen=True, slots=True)
class QualityCheckResult:
    """单个测点单个时刻的质量检查结果。"""

    sensor_id: str
    observed_at: datetime
    grade: QualityGrade
    issues: frozenset[QualityIssue]
    reasons: tuple[str, ...]

    def ok(self) -> bool:
        """是否可进入诊断（非 BAD）。"""
        return self.grade != QualityGrade.BAD

    def is_anomalous(self) -> bool:
        """是否为 BAD（需生成测点异常预警）。"""
        return self.grade == QualityGrade.BAD


@dataclass(frozen=True, slots=True)
class QualityReport:
    """质量报告（一个设备一批数据）。"""

    equipment_id: str
    generated_at: datetime
    results: tuple[QualityCheckResult, ...]
    bad_count: int
    suspect_count: int
    good_count: int

    @classmethod
    def build(
        cls,
        equipment_id: str,
        generated_at: datetime,
        results: tuple[QualityCheckResult, ...],
    ) -> QualityReport:
        """从结果列表构建报告。"""
        bad = sum(1 for r in results if r.grade == QualityGrade.BAD)
        suspect = sum(1 for r in results if r.grade == QualityGrade.SUSPECT)
        good = len(results) - bad - suspect
        return cls(
            equipment_id=equipment_id,
            generated_at=generated_at,
            results=results,
            bad_count=bad,
            suspect_count=suspect,
            good_count=good,
        )

    def filter_by_sensor(self, sensor_id: str) -> tuple[QualityCheckResult, ...]:
        """按测点过滤结果。"""
        return tuple(r for r in self.results if r.sensor_id == sensor_id)

    def filter_bad(self) -> tuple[QualityCheckResult, ...]:
        """返回所有 BAD 结果。"""
        return tuple(r for r in self.results if r.grade == QualityGrade.BAD)

    def size(self) -> int:
        """结果数量。"""
        return len(self.results)
