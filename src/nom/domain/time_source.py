"""时间源与偏差判定（F-SYS-10、ADR-0017、GB/T 46129 7.4.2.4）。

纯函数：不访问网络、不读文件、不依赖框架。NTP 探测由适配器完成，
本模块只做"探测结果 → 来源与自检结论"的确定性判定。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

__all__ = [
    "TimeCheckOutcome",
    "TimeProbeReading",
    "TimeSource",
    "evaluate_probe",
]


class TimeSource(StrEnum):
    """时间标签来源。"""

    NTP = "ntp"
    LOCAL = "local"


@dataclass(frozen=True, slots=True)
class TimeProbeReading:
    """一次时间源探测的原始结果。"""

    reachable: bool
    offset_ms: float | None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class TimeCheckOutcome:
    """时间源自检结论。"""

    ok: bool
    source: TimeSource
    detail: str


def evaluate_probe(
    *,
    enabled: bool,
    servers_configured: bool,
    max_offset_ms: float,
    reading: TimeProbeReading,
) -> TimeCheckOutcome:
    """根据配置与探测结果判定来源及自检是否通过。

    规则（ADR-0017 §3）：

    - 未启用或未配置服务器：降级 ``local``，自检通过；
    - 不可达：降级 ``local``，自检通过（不阻断本地部署）；
    - 可达且偏差在阈值内：来源 ``ntp``，通过；
    - 可达但偏差超阈值：来源 ``local``，自检失败。
    """
    if max_offset_ms <= 0:
        raise ValueError(f"max_offset_ms 必须 > 0，当前值: {max_offset_ms}")

    if not enabled:
        return TimeCheckOutcome(True, TimeSource.LOCAL, "时间同步已关闭，使用本地时间")
    if not servers_configured:
        return TimeCheckOutcome(True, TimeSource.LOCAL, "未配置 NTP 服务器，已降级为本地时间")
    if not reading.reachable:
        detail = "NTP 不可达，已降级为本地时间"
        if reading.detail:
            detail = f"{detail}（{reading.detail}）"
        return TimeCheckOutcome(True, TimeSource.LOCAL, detail)
    if reading.offset_ms is None:
        return TimeCheckOutcome(True, TimeSource.LOCAL, "NTP 未返回有效偏差，已降级为本地时间")

    offset = abs(reading.offset_ms)
    if offset > max_offset_ms:
        return TimeCheckOutcome(
            False,
            TimeSource.LOCAL,
            f"时间偏差 {offset:.1f} ms 超过阈值 {max_offset_ms:.1f} ms，拒绝使用 NTP 时间",
        )
    return TimeCheckOutcome(
        True,
        TimeSource.NTP,
        f"NTP 已同步，偏差 {offset:.1f} ms（阈值 {max_offset_ms:.1f} ms）",
    )
