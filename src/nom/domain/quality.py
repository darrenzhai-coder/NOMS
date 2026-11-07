"""领域层：数据质量位（ADR-0007 ★1/★9、GB/T 46129 6.1.4.2）。

质量位统一为五值，供端口、适配器与质量门共用：

- ``good``：未发现问题；
- ``suspect``：可疑（非致命质量问题）；
- ``bad``：不可用于诊断/评分；
- ``missing``：数据源明确声明该点缺失；
- ``unknown``：数据源未提供质量信息，**不等于 good**。

``QualityGrade`` 原位于 ``adapters/quality_gate.py``，按 ADR-0007 ★9 迁至
领域层，避免领域对象与适配器互相依赖（C-ARCH-01）。
"""

from __future__ import annotations

from enum import StrEnum

__all__ = ["QUALITY_VALUES", "QualityGrade"]


#: 允许的质量位取值（ADR-0007 §1）。
QUALITY_VALUES: frozenset[str] = frozenset(
    {"good", "suspect", "bad", "missing", "unknown"}
)


class QualityGrade(StrEnum):
    """质量等级（五值）。"""

    GOOD = "good"
    SUSPECT = "suspect"
    BAD = "bad"
    MISSING = "missing"
    UNKNOWN = "unknown"

    def ok(self) -> bool:
        """是否可进入诊断/评分（仅排除 BAD，保守口径见 ADR-0007 ★7）。"""
        return self != QualityGrade.BAD

    def is_anomalous(self) -> bool:
        """是否为 BAD（需生成测点异常预警）。"""
        return self == QualityGrade.BAD