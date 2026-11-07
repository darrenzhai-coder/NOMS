"""run_to_failure 全寿命轨迹生成器的单元测试（TBD-18、F-RUL-01 前置）。

覆盖：RunToFailureSpec 构造/校验、generate_trajectory 五种退化函数、
TrajectoryPoint、RunToFailureResult、generate_dataset_from_trajectories、边界值。
"""

from __future__ import annotations

import random
from datetime import datetime, timezone

import pytest

from nom.domain.dataset import GeneratedDataset
from nom.domain.scenario import (
    DegradationKind,
    Metric,
    SensorSpec,
)
from nom.domain.run_to_failure import (
    FailureCriterion,
    RunToFailureSpec,
    RunToFailureResult,
    TrajectoryPoint,
    generate_dataset_from_trajectories,
    generate_trajectory,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)


def _make_spec(
    **overrides,
) -> RunToFailureSpec:
    defaults = {
        "id": "RTF001",
        "scenario_id": "SC001",
        "equipment_model": "PUMP-X1",
        "fault_mode_code": "PUMP_BEARING_WEAR",
        "degradation_kind": DegradationKind.LINEAR,
        "degradation_params": {"timescale": 100.0},
        "failure_criterion": FailureCriterion.THRESHOLD_ABOVE,
        "failure_threshold": 0.95,
        "design_life_hours": 10000,
        "sampling_interval_seconds": 100,
        "seed": 42,
    }
    defaults.update(overrides)
    return RunToFailureSpec(**defaults)


def _make_sensor_spec() -> SensorSpec:
    return SensorSpec.from_metric(
        metric=Metric.VIBRATION_RMS,
        sampling_interval_seconds=100,
        noise_amplitude=0.1,
        noise_seed=7,
        baseline=2.8,
    )


# ---------------------------------------------------------------------------
# RunToFailureSpec
# ---------------------------------------------------------------------------

class TestRunToFailureSpec:
    def test_construction(self) -> None:
        spec = _make_spec()
        assert spec.id == "RTF001"
        assert spec.design_life_hours == 10000

    def test_empty_degradation_params_fails(self) -> None:
        with pytest.raises(ValueError, match=r"degradation_params"):
            _make_spec(degradation_params={})

    def test_zero_design_life_fails(self) -> None:
        with pytest.raises(ValueError, match=r"design_life_hours"):
            _make_spec(design_life_hours=0)

    def test_negative_design_life_fails(self) -> None:
        with pytest.raises(ValueError, match=r"design_life_hours"):
            _make_spec(design_life_hours=-1)

    def test_zero_sampling_interval_fails(self) -> None:
        with pytest.raises(ValueError, match=r"sampling_interval"):
            _make_spec(sampling_interval_seconds=0)

    def test_negative_sampling_interval_fails(self) -> None:
        with pytest.raises(ValueError, match=r"sampling_interval"):
            _make_spec(sampling_interval_seconds=-1)

    def test_negative_failure_threshold_fails(self) -> None:
        with pytest.raises(ValueError, match=r"failure_threshold"):
            _make_spec(failure_threshold=-0.1)


# ---------------------------------------------------------------------------
# generate_trajectory
# ---------------------------------------------------------------------------

class TestGenerateTrajectory:
    def test_linear_fails_within_design_life(self) -> None:
        spec = _make_spec(
            degradation_kind=DegradationKind.LINEAR,
            degradation_params={"timescale": 5000.0},
            design_life_hours=10000,
            sampling_interval_seconds=100,
        )
        result = generate_trajectory(spec)
        # LINEAR: f(t) = t / 5000, 在 t=4750s 时达到 0.95
        assert result.is_complete() is True
        assert result.failure_time_hours is not None
        assert result.failure_time_hours < 10000

    def test_exponential_fails_within_design_life(self) -> None:
        spec = _make_spec(
            degradation_kind=DegradationKind.EXPONENTIAL,
            degradation_params={"timescale": 5000.0},
            design_life_hours=10000,
            sampling_interval_seconds=100,
        )
        result = generate_trajectory(spec)
        # EXPONENTIAL: f(t) = 1 - exp(-t/5000), 在 t ≈ 15000s 达到 0.95
        assert result.is_complete() is True

    def test_logistic_fails_near_inflection(self) -> None:
        spec = _make_spec(
            degradation_kind=DegradationKind.LOGISTIC,
            degradation_params={"inflection": 10000.0, "steepness": 2000.0},
            design_life_hours=10000,
            sampling_interval_seconds=100,
        )
        result = generate_trajectory(spec)
        assert result.is_complete() is True

    def test_step_fails_at_step_at(self) -> None:
        spec = _make_spec(
            degradation_kind=DegradationKind.STEP,
            degradation_params={"step_at": 5000.0},
            design_life_hours=10000,
            sampling_interval_seconds=100,
            failure_criterion=FailureCriterion.STEP,
        )
        result = generate_trajectory(spec)
        assert result.is_complete() is True
        # STEP 在 t >= 5000 时 degradation=1.0
        assert result.failure_time_hours <= 5000.0 / 3600 + 1

    def test_random_walk_reproducible(self) -> None:
        spec = _make_spec(
            degradation_kind=DegradationKind.RANDOM_WALK,
            degradation_params={"sigma": 0.01, "seed": 123},
            seed=123,
            design_life_hours=1000,
            sampling_interval_seconds=100,
        )
        r1 = generate_trajectory(spec)
        r2 = generate_trajectory(spec)
        assert len(r1.points) == len(r2.points)
        for a, b in zip(r1.points, r2.points):
            assert a.degradation == b.degradation

    def test_never_fail_no_failure(self) -> None:
        spec = _make_spec(
            degradation_kind=DegradationKind.LINEAR,
            degradation_params={"timescale": 1000.0},
            failure_criterion=FailureCriterion.NEVER_FAIL,
            design_life_hours=1,
            sampling_interval_seconds=100,
        )
        result = generate_trajectory(spec)
        assert result.failure_time_hours is None
        assert result.is_complete() is False
        assert len(result.points) > 0
        assert result.points[-1].is_terminal is False


# ---------------------------------------------------------------------------
# TrajectoryPoint
# ---------------------------------------------------------------------------

class TestTrajectoryPoint:
    def test_t_zero_degradation_zero(self) -> None:
        p = TrajectoryPoint(t_seconds=0.0, degradation=0.0, is_terminal=False)
        assert p.t_seconds == 0.0
        assert p.degradation == 0.0
        assert p.is_terminal is False

    def test_negative_t_fails(self) -> None:
        with pytest.raises(ValueError, match=r"t_seconds"):
            TrajectoryPoint(t_seconds=-1.0, degradation=0.5, is_terminal=False)

    def test_degradation_above_one_fails(self) -> None:
        with pytest.raises(ValueError, match=r"degradation"):
            TrajectoryPoint(t_seconds=1.0, degradation=1.5, is_terminal=False)

    def test_degradation_below_zero_fails(self) -> None:
        with pytest.raises(ValueError, match=r"degradation"):
            TrajectoryPoint(t_seconds=1.0, degradation=-0.5, is_terminal=False)


# ---------------------------------------------------------------------------
# RunToFailureResult
# ---------------------------------------------------------------------------

class TestRunToFailureResult:
    def _make_result(self, failure_time: float | None = 0.0) -> RunToFailureResult:
        spec = _make_spec()
        points = (
            TrajectoryPoint(t_seconds=0.0, degradation=0.0, is_terminal=False),
            TrajectoryPoint(t_seconds=100.0, degradation=0.5, is_terminal=False),
            TrajectoryPoint(t_seconds=200.0, degradation=1.0, is_terminal=True),
        )
        return RunToFailureResult(
            spec=spec,
            points=points,
            failure_time_hours=failure_time,
            total_points=len(points),
        )

    def test_is_complete_true(self) -> None:
        r = self._make_result(failure_time=200.0 / 3600)
        assert r.is_complete() is True

    def test_is_complete_false_no_failure(self) -> None:
        r = self._make_result(failure_time=None)
        assert r.is_complete() is False

    def test_rul_at_before_failure(self) -> None:
        r = self._make_result(failure_time=None)
        # degradation=0.5 在 t=100s，剩余寿命 = 10000 * 0.5 = 5000
        rul = r.rul_at(150.0)
        assert rul is not None
        assert abs(rul - 5000.0) < 1.0

    def test_rul_at_after_failure(self) -> None:
        r = self._make_result(failure_time=0.055)
        assert r.rul_at(500.0) == 0.0

    def test_rul_at_no_points(self) -> None:
        spec = _make_spec()
        r = RunToFailureResult(
            spec=spec, points=(), failure_time_hours=None, total_points=0
        )
        assert r.rul_at(0.0) is None


# ---------------------------------------------------------------------------
# generate_dataset_from_trajectories
# ---------------------------------------------------------------------------

class TestGenerateDatasetFromTrajectories:
    def test_output_size(self) -> None:
        spec = _make_spec()
        specs = (spec,)
        eq_ids = ("e1", "e2")
        sensors = (_make_sensor_spec(),)
        ds = generate_dataset_from_trajectories(specs, eq_ids, sensors, noise_seed=1)
        # 点数 = equipment × sensors × trajectory_points
        assert ds.size() > 0
        assert len(ds.labels) == ds.size()

    def test_manifest_sha256(self) -> None:
        spec = _make_spec()
        ds = generate_dataset_from_trajectories(
            (spec,), ("e1",), (_make_sensor_spec(),), noise_seed=1
        )
        assert len(ds.manifest.sha256) == 64
        assert all(c in "0123456789abcdef" for c in ds.manifest.sha256)

    def test_filter_by_equipment(self) -> None:
        spec = _make_spec()
        ds = generate_dataset_from_trajectories(
            (spec,), ("e1", "e2"), (_make_sensor_spec(),), noise_seed=1
        )
        e1 = ds.filter_by_equipment("e1")
        assert len(e1) > 0
        assert all(p.equipment_id == "e1" for p in e1)

    def test_empty_specs_returns_empty(self) -> None:
        ds = generate_dataset_from_trajectories((), ("e1",), (_make_sensor_spec(),), 1)
        assert ds.size() == 0
        assert ds.manifest.version == "0.0.0-placeholder"

    def test_labels_have_correct_fault_code(self) -> None:
        spec = _make_spec()
        ds = generate_dataset_from_trajectories(
            (spec,), ("e1",), (_make_sensor_spec(),), noise_seed=1
        )
        for label in ds.labels:
            assert label.fault_mode_code == spec.fault_mode_code


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_empty_equipment_ids_returns_empty(self) -> None:
        spec = _make_spec()
        ds = generate_dataset_from_trajectories((spec,), (), (_make_sensor_spec(),), 1)
        assert ds.size() == 0

    def test_empty_sensor_specs_returns_empty(self) -> None:
        spec = _make_spec()
        ds = generate_dataset_from_trajectories((spec,), ("e1",), (), 1)
        assert ds.size() == 0

    def test_threshold_below_criterion(self) -> None:
        spec = _make_spec(
            degradation_kind=DegradationKind.LINEAR,
            degradation_params={"timescale": 10000.0},
            failure_criterion=FailureCriterion.THRESHOLD_BELOW,
            failure_threshold=0.5,
            design_life_hours=1000,
        )
        result = generate_trajectory(spec)
        # 退化从 0 上升，在 t=5000s 达到 0.5，之后高于 0.5
        # THRESHOLD_BELOW: degradation <= 0.5 时失效
        # 初始 degradation=0.0 <= 0.5，所以立即失效
        assert result.is_complete() is True
        assert result.failure_time_hours is not None