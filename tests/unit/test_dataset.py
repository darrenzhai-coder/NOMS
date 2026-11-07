"""数据集生成器值对象的单元测试（C-TEST-05、C-AI-03、M1-06）。

覆盖：DataPoint 构造/校验、RulLabel.from_degradation、DatasetManifest、
GeneratedDataset 过滤、边界值。
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nom.domain.dataset import (
    QUALITY_VALUES,
    DataPoint,
    DatasetManifest,
    GeneratedDataset,
    RulLabel,
)
from nom.domain.scenario import Metric

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)


def _make_point(
    eq_id: str = "e1",
    sensor_id: str = "s1",
    **overrides,
) -> DataPoint:
    defaults = {
        "metric": Metric.VIBRATION_RMS,
        "t_seconds": 100.0,
        "value": 5.0,
        "is_anomalous": False,
    }
    defaults.update(overrides)
    return DataPoint(equipment_id=eq_id, sensor_id=sensor_id, **defaults)


def _make_manifest(**overrides) -> DatasetManifest:
    defaults = {
        "version": "1.0.0",
        "generated_at": _NOW,
        "seed": 42,
        "scenario_ids": ("sc1", "sc2"),
        "equipment_ids": ("e1", "e2"),
        "total_points": 100,
        "fault_modes": ("PUMP_BEARING_WEAR", "VALVE_LEAK"),
        "sha256": "a" * 64,
    }
    defaults.update(overrides)
    return DatasetManifest(**defaults)


# ---------------------------------------------------------------------------
# DataPoint
# ---------------------------------------------------------------------------

class TestDataPoint:
    def test_construction(self) -> None:
        p = _make_point()
        assert p.equipment_id == "e1"
        assert p.metric == Metric.VIBRATION_RMS
        assert p.value == 5.0
        assert p.is_anomalous is False

    def test_anomalous_without_fault_code_fails(self) -> None:
        with pytest.raises(ValueError, match=r"fault_mode_code"):
            _make_point(is_anomalous=True, fault_mode_code=None)

    def test_anomalous_with_fault_code_ok(self) -> None:
        p = _make_point(is_anomalous=True, fault_mode_code="X")
        assert p.is_anomalous is True
        assert p.fault_mode_code == "X"

    def test_negative_t_seconds_fails(self) -> None:
        with pytest.raises(ValueError, match=r"t_seconds"):
            _make_point(t_seconds=-1.0)

    def test_degradation_out_of_range_fails(self) -> None:
        with pytest.raises(ValueError, match=r"degradation"):
            _make_point(degradation=1.5)

    def test_degradation_ok(self) -> None:
        p = _make_point(degradation=0.5)
        assert p.degradation == 0.5

    def test_default_quality_is_unknown(self) -> None:
        assert _make_point().quality == "unknown"

    @pytest.mark.parametrize("quality", sorted(QUALITY_VALUES))
    def test_quality_legal_values(self, quality: str) -> None:
        assert _make_point(quality=quality).quality == quality

    def test_quality_illegal_value_fails(self) -> None:
        with pytest.raises(ValueError, match=r"quality"):
            _make_point(quality="degraded")

    def test_frozen(self) -> None:
        p = _make_point()
        with pytest.raises((AttributeError, TypeError)):
            p.value = 10.0


# ---------------------------------------------------------------------------
# RulLabel
# ---------------------------------------------------------------------------

class TestRulLabel:
    def test_construction(self) -> None:
        label = RulLabel(
            equipment_id="e1",
            t_seconds=100.0,
            rul_hours=500.0,
            fault_mode_code="X",
        )
        assert label.rul_hours == 500.0

    def test_from_degradation_zero(self) -> None:
        label = RulLabel.from_degradation(
            eq_id="e1", t=100.0, degradation=0.0, design_life_hours=10000, fault_code="X"
        )
        assert label.rul_hours == 10000.0
        assert label.is_terminal is False

    def test_from_degradation_half(self) -> None:
        label = RulLabel.from_degradation(
            eq_id="e1", t=100.0, degradation=0.5, design_life_hours=10000, fault_code="X"
        )
        assert label.rul_hours == 5000.0

    def test_from_degradation_terminal(self) -> None:
        label = RulLabel.from_degradation(
            eq_id="e1", t=100.0, degradation=0.95, design_life_hours=10000, fault_code="X"
        )
        assert label.is_terminal is True
        assert label.rul_hours == 0.0

    def test_from_degradation_full(self) -> None:
        label = RulLabel.from_degradation(
            eq_id="e1", t=100.0, degradation=1.0, design_life_hours=10000, fault_code="X"
        )
        assert label.is_terminal is True
        assert label.rul_hours == 0.0

    def test_from_degradation_nan(self) -> None:
        label = RulLabel.from_degradation(
            eq_id="e1", t=100.0, degradation=float("nan"), design_life_hours=10000, fault_code="X"
        )
        assert label.rul_hours == 0.0
        assert label.is_terminal is False

    def test_from_degradation_none(self) -> None:
        label = RulLabel.from_degradation(
            eq_id="e1", t=100.0, degradation=None, design_life_hours=10000, fault_code="X"
        )
        assert label.rul_hours == 0.0
        assert label.is_terminal is False

    def test_from_degradation_zero_design_life_fails(self) -> None:
        with pytest.raises(ValueError, match=r"design_life_hours"):
            RulLabel.from_degradation("e1", 100.0, 0.5, 0, "X")

    def test_negative_rul_hours_fails(self) -> None:
        with pytest.raises(ValueError, match=r"rul_hours"):
            RulLabel(
                equipment_id="e1",
                t_seconds=100.0,
                rul_hours=-1.0,
                fault_mode_code="X",
            )

    def test_frozen(self) -> None:
        label = RulLabel(
            equipment_id="e1", t_seconds=100.0, rul_hours=500.0, fault_mode_code="X"
        )
        with pytest.raises((AttributeError, TypeError)):
            label.rul_hours = 0.0


# ---------------------------------------------------------------------------
# DatasetManifest
# ---------------------------------------------------------------------------

class TestDatasetManifest:
    def test_construction(self) -> None:
        m = _make_manifest()
        assert m.seed == 42
        assert m.total_points == 100

    def test_to_dict(self) -> None:
        m = _make_manifest()
        d = m.to_dict()
        assert d["version"] == "1.0.0"
        assert d["seed"] == 42
        assert isinstance(d["scenario_ids"], list)
        assert d["sha256"] == "a" * 64

    def test_sha256_short_fails(self) -> None:
        with pytest.raises(ValueError, match=r"sha256"):
            _make_manifest(sha256="abc")

    def test_sha256_uppercase_fails(self) -> None:
        with pytest.raises(ValueError, match=r"sha256"):
            _make_manifest(sha256="A" * 64)

    def test_negative_total_points_fails(self) -> None:
        with pytest.raises(ValueError, match=r"total_points"):
            _make_manifest(total_points=-1)


# ---------------------------------------------------------------------------
# GeneratedDataset
# ---------------------------------------------------------------------------

class TestGeneratedDataset:
    def _make_dataset(self) -> GeneratedDataset:
        points = (
            _make_point(eq_id="e1", sensor_id="s1", t_seconds=0.0),
            _make_point(eq_id="e1", sensor_id="s2", t_seconds=10.0),
            _make_point(eq_id="e2", sensor_id="s1", t_seconds=0.0, is_anomalous=True, fault_mode_code="X"),
        )
        labels = (
            RulLabel.from_degradation("e1", 100.0, 0.5, 10000, "X"),
        )
        manifest = _make_manifest(total_points=len(points))
        return GeneratedDataset(manifest=manifest, points=points, labels=labels)

    def test_filter_by_equipment(self) -> None:
        ds = self._make_dataset()
        e1 = ds.filter_by_equipment("e1")
        assert len(e1) == 2
        assert all(p.equipment_id == "e1" for p in e1)

    def test_filter_by_sensor(self) -> None:
        ds = self._make_dataset()
        s1 = ds.filter_by_sensor("s1")
        assert len(s1) == 2
        assert all(p.sensor_id == "s1" for p in s1)

    def test_filter_anomalous(self) -> None:
        ds = self._make_dataset()
        anom = ds.filter_anomalous()
        assert len(anom) == 1
        assert anom[0].is_anomalous is True

    def test_size(self) -> None:
        ds = self._make_dataset()
        assert ds.size() == 3

    def test_empty(self) -> None:
        ds = GeneratedDataset.empty()
        assert ds.size() == 0
        assert ds.manifest.version == "0.0.0-placeholder"


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_zero_t_seconds_ok(self) -> None:
        p = _make_point(t_seconds=0.0)
        assert p.t_seconds == 0.0

    def test_zero_rul_hours_ok(self) -> None:
        label = RulLabel(
            equipment_id="e1", t_seconds=0.0, rul_hours=0.0, fault_mode_code="X"
        )
        assert label.rul_hours == 0.0

    def test_negative_rul_lower_fails(self) -> None:
        with pytest.raises(ValueError, match=r"rul_lower_hours"):
            RulLabel(
                equipment_id="e1",
                t_seconds=100.0,
                rul_hours=500.0,
                rul_lower_hours=-1.0,
                fault_mode_code="X",
            )

    def test_negative_rul_upper_fails(self) -> None:
        with pytest.raises(ValueError, match=r"rul_upper_hours"):
            RulLabel(
                equipment_id="e1",
                t_seconds=100.0,
                rul_hours=500.0,
                rul_upper_hours=-1.0,
                fault_mode_code="X",
            )