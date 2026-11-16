"""``Clock`` 的系统实现（外部不确定性只出现在适配器，C-ARCH-04）。"""

from __future__ import annotations

from datetime import UTC, datetime

__all__ = ["SystemClock"]


class SystemClock:
    """基于系统时间的 UTC 时钟。

    ``time_source`` 由装配根根据 NTP 探测结果传入（ADR-0017）；
    未显式声明时保守标记为 ``local``，不伪造同步状态。
    """

    __slots__ = ("_time_source",)

    def __init__(self, time_source: str = "local") -> None:
        self._time_source = str(time_source)

    @property
    def time_source(self) -> str:
        """返回时间来源：``ntp`` 或 ``local``。"""
        return self._time_source

    def now_utc(self) -> datetime:
        """返回当前 UTC 时间（带 ``UTC`` 时区）。"""
        return datetime.now(UTC)
