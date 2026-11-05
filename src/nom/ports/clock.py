"""时钟端口（C-ARCH-04）。

业务代码禁止直接调用 ``datetime.now()``；时间必须经本端口注入，
以保证测试可重放、审计时间可核验。
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

__all__ = ["Clock"]


@runtime_checkable
class Clock(Protocol):
    """时间来源。"""

    def now_utc(self) -> datetime:
        """返回带时区的 UTC 当前时间。"""
        ...
