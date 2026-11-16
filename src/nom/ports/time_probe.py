"""时间源探测端口（F-SYS-10、ADR-0017）。

应用层只依赖本协议；真实 SNTP 查询由适配器实现，测试使用确定性替身。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from nom.domain.time_source import TimeProbeReading

__all__ = ["TimeProbe"]


@runtime_checkable
class TimeProbe(Protocol):
    """时间源探测端口。"""

    def measure(self, servers: tuple[str, ...], timeout_ms: int) -> TimeProbeReading:
        """测量与服务器的偏差。

        ``servers`` 为空时实现必须立即返回不可达，禁止发起网络请求。
        """
        ...
