"""容量估算与告警的单元测试（G13、ADR-0018）。"""

from __future__ import annotations

import pytest

from nom.application.capacity_alert import evaluate_capacity
from nom.domain.capacity_model import (
    CapacityInputs,
    bytes_to_gb,
    compare_measured,
    estimate,
)

pytestmark = pytest.mark.unit


def test_default_inputs_match_d8() -> None:
    inputs = CapacityInputs()
    assert inputs.equipment_count == 2000
    assert inputs.sensor_count == 20000
    assert inputs.retention_days == 540
    assert inputs.concurrent_users == 30


def test_estimate_formula_is_deterministic() -> None:
    inputs = CapacityInputs(
        sensor_count=10,
        sample_interval_seconds=1.0,
        retention_days=1,
        bytes_per_sample=1.0,
        storage_overhead_factor=1.0,
        memory_base_mb=0.0,
        memory_mb_per_user=0.0,
        memory_mb_per_10k_sensors=0.0,
        cpu_cores_min=1,
    )
    result = estimate(inputs)
    assert result.ingest_points_per_sec == 10.0
    assert result.raw_samples_per_day == 864_000.0
    assert result.storage_gb == pytest.approx(864_000.0 / 1024**3)
    assert result.memory_gb == 0.0


def test_estimate_payload_has_versions_and_inputs() -> None:
    payload = estimate(CapacityInputs()).to_dict()
    assert payload["model_version"] == "capacity-1.0.0"
    assert payload["estimate"]["cpu_cores"] >= 2
    assert payload["inputs"]["sensor_count"] == 20000


def test_compare_measured_pending_when_missing() -> None:
    result = compare_measured(100.0, None)
    assert result.pending is True
    assert result.within_tolerance is True


def test_compare_measured_within_and_beyond_tolerance() -> None:
    ok = compare_measured(105.0, 100.0, tolerance=0.20)
    assert ok.pending is False
    assert ok.within_tolerance is True
    bad = compare_measured(130.0, 100.0, tolerance=0.20)
    assert bad.within_tolerance is False


def test_compare_measured_rejects_non_positive_tolerance() -> None:
    with pytest.raises(ValueError):
        compare_measured(1.0, 1.0, tolerance=0)


def test_capacity_alert_warns_at_threshold() -> None:
    alert = evaluate_capacity(85, 100)
    assert alert.warning is True
    assert "告警" in alert.detail


def test_capacity_alert_without_limit_is_informational() -> None:
    alert = evaluate_capacity(85, None)
    assert alert.warning is False
    assert "未配置上限" in alert.detail


def test_bytes_to_gb_uses_binary_units() -> None:
    assert bytes_to_gb(1024**3) == 1.0
