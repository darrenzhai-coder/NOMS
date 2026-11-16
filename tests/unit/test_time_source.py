"""时间源判定与来源标记的单元测试（F-SYS-10、ADR-0017）。"""

from __future__ import annotations

import pytest

from nom.adapters.clock_system import SystemClock
from nom.application.config import TimeSourceConfig
from nom.application.time_sync import TimeSyncService, clock_source
from nom.domain.time_source import TimeProbeReading, TimeSource, evaluate_probe
from nom.ports.data_source import DataPoint

pytestmark = pytest.mark.unit


class _FakeProbe:
    def __init__(self, reading: TimeProbeReading) -> None:
        self.reading = reading
        self.calls: list[tuple[tuple[str, ...], int]] = []

    def measure(self, servers: tuple[str, ...], timeout_ms: int) -> TimeProbeReading:
        self.calls.append((servers, timeout_ms))
        return self.reading


def test_disabled_degrades_to_local_without_failure() -> None:
    outcome = evaluate_probe(
        enabled=False,
        servers_configured=True,
        max_offset_ms=100,
        reading=TimeProbeReading(True, 0.0),
    )
    assert outcome.ok is True
    assert outcome.source is TimeSource.LOCAL


def test_no_servers_degrades_to_local_without_failure() -> None:
    outcome = evaluate_probe(
        enabled=True,
        servers_configured=False,
        max_offset_ms=100,
        reading=TimeProbeReading(False, None),
    )
    assert outcome.ok is True
    assert outcome.source is TimeSource.LOCAL
    assert "未配置" in outcome.detail


def test_unreachable_degrades_to_local_without_failure() -> None:
    outcome = evaluate_probe(
        enabled=True,
        servers_configured=True,
        max_offset_ms=100,
        reading=TimeProbeReading(False, None, "timeout"),
    )
    assert outcome.ok is True
    assert outcome.source is TimeSource.LOCAL


def test_offset_within_threshold_marks_ntp() -> None:
    outcome = evaluate_probe(
        enabled=True,
        servers_configured=True,
        max_offset_ms=100,
        reading=TimeProbeReading(True, -12.5),
    )
    assert outcome.ok is True
    assert outcome.source is TimeSource.NTP


def test_offset_over_threshold_fails_and_rejects_ntp() -> None:
    outcome = evaluate_probe(
        enabled=True,
        servers_configured=True,
        max_offset_ms=10,
        reading=TimeProbeReading(True, 11.0),
    )
    assert outcome.ok is False
    assert outcome.source is TimeSource.LOCAL


def test_invalid_threshold_rejected() -> None:
    with pytest.raises(ValueError):
        evaluate_probe(
            enabled=True,
            servers_configured=True,
            max_offset_ms=0,
            reading=TimeProbeReading(True, 0.0),
        )


def test_time_sync_service_does_not_probe_when_disabled() -> None:
    probe = _FakeProbe(TimeProbeReading(True, 0.0))
    config = TimeSourceConfig(enabled=False, servers=("ntp.example",), timeout_ms=200)
    result = TimeSyncService(probe).evaluate(config)
    assert result.outcome.source is TimeSource.LOCAL
    assert probe.calls == [((), 200)]


def test_time_sync_service_reports_ntp_source() -> None:
    probe = _FakeProbe(TimeProbeReading(True, 3.0))
    config = TimeSourceConfig(enabled=True, servers=("ntp.example",))
    result = TimeSyncService(probe).evaluate(config)
    assert result.outcome.source is TimeSource.NTP
    assert probe.calls == [(("ntp.example",), 500)]


def test_system_clock_declares_source() -> None:
    assert SystemClock("ntp").time_source == "ntp"
    assert SystemClock().time_source == "local"
    assert clock_source(SystemClock("ntp")) == "ntp"


def test_data_point_defaults_to_local() -> None:
    from datetime import UTC, datetime

    point = DataPoint(
        sensor_id="s1",
        metric="temp",
        observed_at=datetime(2026, 1, 1, tzinfo=UTC),
        value=1.0,
    )
    assert point.time_source == "local"
