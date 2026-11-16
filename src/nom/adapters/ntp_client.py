"""SNTP 时间源探测适配器（F-SYS-10、ADR-0017）。

仅使用标准库；离线或超时后返回不可达，由应用层降级为 ``local``。
本模块是唯一允许读取系统时间的探测实现。
"""

from __future__ import annotations

import socket
import struct
import time

from nom.domain.time_source import TimeProbeReading
from nom.ports.time_probe import TimeProbe

__all__ = ["SntpTimeProbe"]

#: NTP 纪元到 Unix 纪元的秒数差。
_NTP_EPOCH_OFFSET = 2_208_988_800
_MS_PER_SECOND = 1000.0


class SntpTimeProbe(TimeProbe):
    """基于 UDP 123 的 SNTP 查询实现。"""

    def measure(self, servers: tuple[str, ...], timeout_ms: int) -> TimeProbeReading:
        """依次尝试服务器；全部失败返回不可达。"""
        if not servers:
            return TimeProbeReading(False, None, "未配置 NTP 服务器")
        if timeout_ms <= 0:
            return TimeProbeReading(False, None, f"timeout_ms 非法: {timeout_ms}")

        last_error = ""
        for server in servers:
            try:
                offset_ms, detail = self._query(server, timeout_ms)
            except (OSError, ValueError, struct.error) as exc:
                last_error = f"{server}: {exc}"
                continue
            return TimeProbeReading(True, offset_ms, detail)
        return TimeProbeReading(False, None, last_error or "所有 NTP 服务器不可达")

    @staticmethod
    def _query(server: str, timeout_ms: int) -> tuple[float, str]:
        """查询单个服务器并返回本地时钟相对 NTP 的偏移（毫秒）。"""
        timeout_s = max(timeout_ms / _MS_PER_SECOND, 0.05)
        request = b"\x1b" + b"\0" * 47
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout_s)
            t1 = time.time()
            sock.sendto(request, (server, 123))
            payload, _addr = sock.recvfrom(48)
            t4 = time.time()
        if len(payload) < 48:
            raise ValueError(f"响应长度不足: {len(payload)}")

        seconds, fraction = struct.unpack("!II", payload[40:48])
        t3 = (seconds - _NTP_EPOCH_OFFSET) + fraction / 2**32
        midpoint = (t1 + t4) / 2.0
        offset_ms = (t3 - midpoint) * _MS_PER_SECOND
        return offset_ms, f"服务器 {server} 响应正常"
