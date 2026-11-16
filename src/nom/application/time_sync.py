"""时间源应用服务（F-SYS-10、ADR-0017）。

把配置与探测端口组合为确定性判定；不直接访问网络或系统时间。
"""

from __future__ import annotations

from dataclasses import dataclass

from nom.application.config import TimeSourceConfig
from nom.domain.time_source import (
    TimeCheckOutcome,
    TimeProbeReading,
    TimeSource,
    evaluate_probe,
)
from nom.ports.time_probe import TimeProbe

__all__ = ["TimeSyncService", "TimeSyncResult", "clock_source"]


@dataclass(frozen=True, slots=True)
class TimeSyncResult:
    """探测原始结果与判定结论。"""

    reading: TimeProbeReading
    outcome: TimeCheckOutcome


class TimeSyncService:
    """时间源自检服务。"""

    __slots__ = ("_probe",)

    def __init__(self, probe: TimeProbe) -> None:
        self._probe = probe

    def evaluate(self, config: TimeSourceConfig) -> TimeSyncResult:
        """执行一次探测并给出结论；配置无服务器时探测端口不得联网。"""
        servers = tuple(config.servers) if config.enabled else ()
        reading = self._probe.measure(servers, config.timeout_ms)
        outcome = evaluate_probe(
            enabled=config.enabled,
            servers_configured=bool(servers),
            max_offset_ms=config.max_offset_ms,
            reading=reading,
        )
        return TimeSyncResult(reading=reading, outcome=outcome)


def clock_source(clock: object) -> str:
    """读取时钟实现的时间来源；未声明来源时保守按 ``local`` 处理。"""
    value = getattr(clock, "time_source", TimeSource.LOCAL.value)
    return str(value)
