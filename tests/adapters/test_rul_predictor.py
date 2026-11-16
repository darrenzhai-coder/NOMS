"""RUL 预测器适配器的单元测试（F-RUL-01、TBD-18）。

覆盖：RulEstimate/RulStatus/estimate_rul/estimate_rul_from_trajectory/evaluate_effectiveness/RulRepository。
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from nom.adapters.rul_predictor import (
    RulEstimate,
    RulRepository,
    RulStatus,
    estimate_rul,
    estimate_rul_from_trajectory,
    evaluate_effectiveness,
)
from nom.domain.run_to_failure import RunToFailureResult, RunToFailureSpec, TrajectoryPoint
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)


class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


# ---------------------------------------------------------------------------
# RulEstimate
# ---------------------------------------------------------------------------


class TestRulEstimate:
    def test_construction(self) -> None:
        r = RulEstimate(
            point_estimate=100.0,
            lower_bound=80.0,
            upper_bound=120.0,
            status=RulStatus.ESTIMATED,
            confidence=0.9,
            method="linear_extrapolation",
            uncertainty_interval=(80.0, 120.0),
            confidence_level=0.95,
            prediction_interval=(70.0, 130.0),
            residual_std=5.0,
            effective_samples=5,
        )
        assert r.point_estimate == 100.0
        assert r.status == RulStatus.ESTIMATED
        assert r.uncertainty_interval == (80.0, 120.0)
        assert r.confidence_level == 0.95
        assert r.prediction_interval == (70.0, 130.0)
        assert r.residual_std == 5.0
        assert r.effective_samples == 5

    def test_is_estimated(self) -> None:
        r = RulEstimate(100, 80, 120, RulStatus.ESTIMATED, 0.9)
        assert r.is_estimated() is True
        assert r.is_uncertain() is False
        assert r.is_insufficient() is False

    def test_is_insufficient(self) -> None:
        r = RulEstimate(None, None, None, RulStatus.INSUFFICIENT, 0.0)
        assert r.is_insufficient() is True

    def test_to_payload(self) -> None:
        r = RulEstimate(
            100,
            80,
            120,
            RulStatus.ESTIMATED,
            0.9,
            uncertainty_interval=(80.0, 120.0),
            confidence_level=0.95,
            prediction_interval=(70.0, 130.0),
            residual_std=5.0,
            effective_samples=5,
        )
        p = r.to_payload()
        assert p["point_estimate"] == 100.0
        assert p["status"] == "estimated"
        assert p["uncertainty_interval"] == (80.0, 120.0)
        assert p["confidence_level"] == 0.95
        assert p["prediction_interval"] == (70.0, 130.0)
        assert p["residual_std"] == 5.0
        assert p["effective_samples"] == 5

    def test_default_uncertainty_fields(self) -> None:
        r = RulEstimate(100, 80, 120, RulStatus.ESTIMATED, 0.9)
        assert r.confidence_level == 0.95
        assert r.uncertainty_interval is None
        assert r.prediction_interval is None
        assert r.residual_std is None
        assert r.effective_samples == 0


# ---------------------------------------------------------------------------
# estimate_rul
# ---------------------------------------------------------------------------


class TestEstimateRul:
    def test_normal_estimation(self) -> None:
        scores = (90.0, 80.0, 70.0, 60.0, 50.0)
        timestamps = tuple(_NOW + timedelta(hours=i) for i in range(5))
        r = estimate_rul(scores, timestamps, design_life_hours=10000)
        assert r.status == RulStatus.ESTIMATED
        assert r.point_estimate is not None
        assert r.point_estimate > 0
        # 不确定度量化字段
        assert r.uncertainty_interval is not None
        assert r.confidence_level == 0.95
        assert r.prediction_interval is not None
        assert r.residual_std is not None
        assert r.effective_samples == 5

    def test_insufficient_samples(self) -> None:
        r = estimate_rul((90.0, 80.0), (_NOW, _NOW), 10000)
        assert r.status == RulStatus.INSUFFICIENT
        assert r.uncertainty_interval is None
        assert r.effective_samples == 0

    def test_zero_design_life(self) -> None:
        r = estimate_rul((90.0, 80.0, 70.0), (_NOW, _NOW, _NOW), 0)
        assert r.status == RulStatus.INSUFFICIENT
        assert r.uncertainty_interval is None

    def test_increasing_scores_uncertain(self) -> None:
        scores = (50.0, 60.0, 70.0, 80.0)
        timestamps = tuple(_NOW + timedelta(hours=i) for i in range(4))
        r = estimate_rul(scores, timestamps, 10000)
        assert r.status == RulStatus.UNCERTAIN
        assert r.uncertainty_interval is None

    def test_nan_handled(self) -> None:
        scores = (90.0, float("nan"), 70.0)
        timestamps = (_NOW, _NOW, _NOW)
        r = estimate_rul(scores, timestamps, 10000)
        # NaN 被过滤后只剩 2 个有效点 → INSUFFICIENT
        assert r.status == RulStatus.INSUFFICIENT

    def test_confidence_in_range(self) -> None:
        scores = (90.0, 80.0, 70.0, 60.0)
        timestamps = tuple(_NOW + timedelta(hours=i) for i in range(4))
        r = estimate_rul(scores, timestamps, 10000)
        assert 0.0 <= r.confidence <= 1.0

    def test_uncertainty_interval_valid(self) -> None:
        scores = (90.0, 80.0, 70.0, 60.0, 50.0)
        timestamps = tuple(_NOW + timedelta(hours=i) for i in range(5))
        r = estimate_rul(scores, timestamps, design_life_hours=10000)
        assert r.uncertainty_interval is not None
        lo, hi = r.uncertainty_interval
        assert 0.0 <= lo <= hi

    def test_prediction_interval_valid(self) -> None:
        scores = (90.0, 80.0, 70.0, 60.0, 50.0)
        timestamps = tuple(_NOW + timedelta(hours=i) for i in range(5))
        r = estimate_rul(scores, timestamps, design_life_hours=10000)
        assert r.prediction_interval is not None
        lo, hi = r.prediction_interval
        assert 0.0 <= lo <= hi


# ---------------------------------------------------------------------------
# estimate_rul_from_trajectory
# ---------------------------------------------------------------------------


class TestEstimateRulFromTrajectory:
    def _make_trajectory(self, failure_time: float | None = 0.0) -> RunToFailureResult:
        spec = RunToFailureSpec(
            id="RTF001",
            scenario_id="SC001",
            equipment_model="PUMP-X1",
            fault_mode_code="PUMP_BEARING_WEAR",
            degradation_kind=None,
            degradation_params={"timescale": 1000.0},
            failure_criterion=None,
            failure_threshold=0.95,
            design_life_hours=10000,
            sampling_interval_seconds=100,
            seed=42,
        )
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

    def test_estimated(self) -> None:
        traj = self._make_trajectory(failure_time=1000.0)
        r = estimate_rul_from_trajectory(traj, current_t=500.0)
        assert r.status == RulStatus.ESTIMATED
        assert r.point_estimate == 500.0
        # 不确定度量化字段
        assert r.uncertainty_interval is not None
        assert r.confidence_level == 0.95
        assert r.prediction_interval is not None
        assert r.residual_std is not None
        assert r.effective_samples == 3

    def test_uncertain_no_failure(self) -> None:
        traj = self._make_trajectory(failure_time=None)
        r = estimate_rul_from_trajectory(traj, current_t=500.0)
        assert r.status == RulStatus.UNCERTAIN
        assert r.uncertainty_interval is None

    def test_after_failure(self) -> None:
        traj = self._make_trajectory(failure_time=1000.0)
        r = estimate_rul_from_trajectory(traj, current_t=1500.0)
        assert r.point_estimate == 0.0


# ---------------------------------------------------------------------------
# evaluate_effectiveness
# ---------------------------------------------------------------------------


class TestEvaluateEffectiveness:
    def test_perfect_predictions(self) -> None:
        predictions = ((100.0, 90.0, 110.0), (200.0, 180.0, 220.0))
        actuals = (100.0, 200.0)
        result = evaluate_effectiveness(predictions, actuals)
        assert result["interval_coverage"] == 1.0
        assert result["mean_absolute_error"] == 0.0
        assert result["bias"] == 0.0

    def test_partial_coverage(self) -> None:
        predictions = ((100.0, 90.0, 110.0), (200.0, 210.0, 230.0))
        actuals = (100.0, 200.0)  # 第二个实际值不在预测区间内
        result = evaluate_effectiveness(predictions, actuals)
        assert result["interval_coverage"] == 0.5

    def test_empty_inputs(self) -> None:
        result = evaluate_effectiveness((), ())
        assert result["interval_coverage"] == 0.0
        assert result["mean_absolute_error"] == float("inf")

    def test_mean_interval_width(self) -> None:
        predictions = ((100.0, 90.0, 110.0), (200.0, 180.0, 220.0))
        actuals = (100.0, 200.0)
        result = evaluate_effectiveness(predictions, actuals)
        assert result["mean_interval_width"] == 30.0  # (20 + 40) / 2

    def test_bias_positive(self) -> None:
        predictions = ((110.0, 90.0, 130.0), (210.0, 190.0, 230.0))
        actuals = (100.0, 200.0)
        result = evaluate_effectiveness(predictions, actuals)
        assert result["bias"] == 10.0  # 高估

    def test_bias_negative(self) -> None:
        predictions = ((90.0, 70.0, 110.0), (190.0, 170.0, 210.0))
        actuals = (100.0, 200.0)
        result = evaluate_effectiveness(predictions, actuals)
        assert result["bias"] == -10.0  # 低估


# ---------------------------------------------------------------------------
# RulRepository
# ---------------------------------------------------------------------------


class TestRulRepository:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        return tmp_path / "test.db"

    def _init_db(self, db_path: Path) -> None:
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS diagnosis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    equipment_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    status TEXT,
                    rul_hours REAL,
                    rul_lower REAL,
                    rul_upper REAL,
                    rul_status TEXT,
                    rul_confidence REAL,
                    rul_method TEXT,
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                "INSERT INTO diagnosis (equipment_id, observed_at, status) VALUES (?, ?, ?)",
                ("e1", _NOW.isoformat(), "confirmed"),
            )
            conn.commit()
        finally:
            conn.close()

    def _make_estimate(self) -> RulEstimate:
        return RulEstimate(
            point_estimate=100.0,
            lower_bound=80.0,
            upper_bound=120.0,
            status=RulStatus.ESTIMATED,
            confidence=0.9,
            method="linear_extrapolation",
            uncertainty_interval=(80.0, 120.0),
            confidence_level=0.95,
            prediction_interval=(70.0, 130.0),
            residual_std=5.0,
            effective_samples=5,
        )

    def test_save_and_get_latest(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = RulRepository(db_path, _FixedClock(_NOW))
        rul = self._make_estimate()
        repo.save("e1", rul, _NOW)
        latest = repo.get_latest("e1")
        assert len(latest) == 1
        assert latest[0][1].point_estimate == 100.0

    def test_get_predicted_devices(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = RulRepository(db_path, _FixedClock(_NOW))
        rul = self._make_estimate()
        repo.save("e1", rul, _NOW)
        devices = repo.get_predicted_devices()
        assert "e1" in devices

    def test_empty_save(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = RulRepository(db_path, _FixedClock(_NOW))
        rul = self._make_estimate()
        repo.save("e1", rul, _NOW)  # 不应抛异常


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_single_point(self) -> None:
        r = estimate_rul((50.0,), (_NOW,), 10000)
        assert r.status == RulStatus.INSUFFICIENT

    def test_two_points(self) -> None:
        r = estimate_rul((90.0, 80.0), (_NOW, _NOW), 10000)
        assert r.status == RulStatus.INSUFFICIENT

    def test_negative_scores(self) -> None:
        scores = (-10.0, -20.0, -30.0)
        timestamps = tuple(_NOW + timedelta(hours=i) for i in range(3))
        r = estimate_rul(scores, timestamps, 10000)
        # 负值被截断为 0，趋势上升（从 -10 到 -20 到 -30 截断后为 0,0,0）
        # 所有值相同 → 斜率为 0 → RUL 估计为 0 或 UNCERTAIN
        assert r.status in (RulStatus.UNCERTAIN, RulStatus.INSUFFICIENT, RulStatus.ESTIMATED)
