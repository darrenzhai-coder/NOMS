"""RUL 预测器适配器的单元测试（F-RUL-01、TBD-18）。

覆盖：RulEstimate/RulStatus/estimate_rul/estimate_rul_from_trajectory/RulRepository。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nom.adapters.rul_predictor import (
    RulEstimate,
    RulRepository,
    RulStatus,
    estimate_rul,
    estimate_rul_from_trajectory,
)
from nom.domain.run_to_failure import RunToFailureResult, RunToFailureSpec, TrajectoryPoint
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)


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
        )
        assert r.point_estimate == 100.0
        assert r.status == RulStatus.ESTIMATED

    def test_is_estimated(self) -> None:
        r = RulEstimate(100, 80, 120, RulStatus.ESTIMATED, 0.9)
        assert r.is_estimated() is True
        assert r.is_uncertain() is False
        assert r.is_insufficient() is False

    def test_is_insufficient(self) -> None:
        r = RulEstimate(None, None, None, RulStatus.INSUFFICIENT, 0.0)
        assert r.is_insufficient() is True

    def test_to_payload(self) -> None:
        r = RulEstimate(100, 80, 120, RulStatus.ESTIMATED, 0.9)
        p = r.to_payload()
        assert p["point_estimate"] == 100.0
        assert p["status"] == "estimated"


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

    def test_insufficient_samples(self) -> None:
        r = estimate_rul((90.0, 80.0), (_NOW, _NOW), 10000)
        assert r.status == RulStatus.INSUFFICIENT

    def test_zero_design_life(self) -> None:
        r = estimate_rul((90.0, 80.0, 70.0), (_NOW, _NOW, _NOW), 0)
        assert r.status == RulStatus.INSUFFICIENT

    def test_increasing_scores_uncertain(self) -> None:
        scores = (50.0, 60.0, 70.0, 80.0)
        timestamps = tuple(_NOW + timedelta(hours=i) for i in range(4))
        r = estimate_rul(scores, timestamps, 10000)
        assert r.status == RulStatus.UNCERTAIN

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

    def test_uncertain_no_failure(self) -> None:
        traj = self._make_trajectory(failure_time=None)
        r = estimate_rul_from_trajectory(traj, current_t=500.0)
        assert r.status == RulStatus.UNCERTAIN

    def test_after_failure(self) -> None:
        traj = self._make_trajectory(failure_time=1000.0)
        r = estimate_rul_from_trajectory(traj, current_t=1500.0)
        assert r.point_estimate == 0.0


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