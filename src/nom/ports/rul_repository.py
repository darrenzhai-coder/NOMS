"""RUL 仓储端口（F-RUL-01）。

应用层只依赖本协议；SQLite 具体读写在 ``nom.adapters.rul_predictor`` 实现。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol, runtime_checkable

__all__ = ["RulRepository"]


@runtime_checkable
class RulRepository(Protocol):
    """RUL 估计查询仓储。"""

    def get_latest(self, eq_id: str, limit: int = 10) -> tuple[tuple[datetime, Any], ...]:
        """返回设备最新的 RUL 估计记录。"""
        ...
