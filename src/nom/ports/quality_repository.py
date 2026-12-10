"""质量仓储端口（F-EQ-03）。

应用层只依赖本协议；SQLite 具体读写在 ``nom.adapters.quality_gate.QualityRepository``。
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from nom.domain.quality_gate import QualityCheckResult, QualityReport

__all__ = ["QualityRepository"]


@runtime_checkable
class QualityRepository(Protocol):
    """质量结果仓储。"""

    def ensure_schema(self, conn: Any) -> None:
        """确保质量结果表存在（幂等）。"""
        ...

    def save(self, report: QualityReport) -> None:
        """保存一批质量结果。"""
        ...

    def get_latest(self, equipment_id: str, limit: int = 10) -> tuple[QualityReport, ...]:
        """返回设备最近的质量报告。"""
        ...

    def get_bad(self, equipment_id: str) -> tuple[QualityCheckResult, ...]:
        """返回设备的全部 BAD 结果。"""
        ...
