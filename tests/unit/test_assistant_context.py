"""运维上下文聚合的单元测试（F-KB-02、ADR-0021 §4）。"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nom.application.assistant_context import build_operations_context
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 11, 19, 10, 0, 0, tzinfo=UTC)


class _FixedClock(Clock):
    def now_utc(self) -> datetime:
        return _NOW

    def now(self) -> datetime:
        return _NOW

    def monotonic(self) -> float:
        return 0.0


def test_context_marks_simulated_source() -> None:
    ctx = build_operations_context(clock=_FixedClock())
    assert ctx.data_source == "simulated"
    assert ctx.generated_at == _NOW


def test_payload_excludes_equipment_full_name_and_raw_values() -> None:
    ctx = build_operations_context(clock=_FixedClock())
    payload = ctx.to_payload()
    text = str(payload)
    # 设备中文全称不得进入上下文（ADR-0021 §4）
    assert "反应堆冷却剂泵" not in text
    device = payload["devices"][0]
    assert device["code"] == "RCP-001"
    sensor = device["sensors"][0]
    assert "ratioToLimit" in sensor
    assert "value" not in sensor
    assert "limit" not in sensor


def test_digest_is_deterministic_and_mentions_source() -> None:
    ctx = build_operations_context(clock=_FixedClock())
    digest = ctx.digest_text()
    assert "simulated" in digest
    assert "health" not in digest.lower()
    assert digest == build_operations_context(clock=_FixedClock()).digest_text()


def test_health_distribution_is_serialized() -> None:
    payload = build_operations_context(clock=_FixedClock()).to_payload()
    distribution = payload["overview"]["healthDistribution"]
    assert distribution["HEALTHY"] == 5
    assert payload["overview"]["openWarnings"] >= 0
