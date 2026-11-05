"""``Clock`` 的系统实现（外部不确定性只出现在适配器，C-ARCH-04）。"""

from __future__ import annotations

from datetime import UTC, datetime

__all__ = ["SystemClock"]


class SystemClock:
    """基于系统时间的 UTC 时钟。"""

    def now_utc(self) -> datetime:
        """返回当前 UTC 时间（带 ``UTC`` 时区）。"""
        return datetime.now(UTC)
