"""数据质量门适配器的单元测试（C-DATA-14、F-EQ-03）。

覆盖：QualityCheckResult/QualityReport/check_quality/QualityRepository。
"""

from __future__ import annotations

import math
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nom.adapters.quality_gate import (
    QualityCheckResult,
    QualityGrade,
    QualityIssue,
    QualityRepository,
    QualityReport,
    check_quality,
)
from nom.domain.config_schema import QualityGateThresholds
from nom.domain.entities import Sensor
from nom.domain.scenario import Metric
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)
_CLOCK = _FixedClock(_NOW)

_THRESHOLDS = QualityGateThresholds(jump_rate_limit=0.1, flatline_points=3)


def _make_sensor(
    sensor_id: str = "s1",
    **overrides,
) -> Sensor:
    defaults = {
        "equipment_id": "e1",
        "metric": "temperature",
        "unit": "℃",
        "range_min": -20.0,
        "range_max": 200.0,
        "sampling_interval_seconds": 60,
    }
    defaults.update(overrides)
    return Sensor(id=sensor_id, **defaults)


def _make_point(
    sensor_id: str = "s1",
    **overrides,
) -> DataPoint:
    defaults = {
        "metric": "temperature",
        "observed_at": _NOW,
        "value": 80.0,
    }
    defaults.update(overrides)
    return DataPoint(sensor_id=sensor_id, **defaults)


def _make_batch(*points: DataPoint) -> TelemetryBatch:
    return TelemetryBatch(
        equipment_id="e1",
        window_start=_NOW,
        window_end=_NOW + timedelta(hours=1),
        points=points,
    )


# ---------------------------------------------------------------------------
# QualityCheckResult
# ---------------------------------------------------------------------------

class TestQualityCheckResult:
    def test_ok_good(self) -> None:
        r = QualityCheckResult(
            sensor_id="s1",
            observed_at=_NOW,
            grade=QualityGrade.GOOD,
            issues=frozenset(),
            reasons=(),
        )
        assert r.ok() is True
        assert r.is_anomalous() is False

    def test_ok_degraded(self) -> None:
        r = QualityCheckResult(
            sensor_id="s1",
            observed_at=_NOW,
            grade=QualityGrade.DEGRADED,
            issues=frozenset({QualityIssue.NON_MONOTONIC}),
            reasons=("时间戳非单调",),
        )
        assert r.ok() is True
        assert r.is_anomalous() is False

    def test_bad(self) -> None:
        r = QualityCheckResult(
            sensor_id="s1",
            observed_at=_NOW,
            grade=QualityGrade.BAD,
            issues=frozenset({QualityIssue.OUT_OF_RANGE}),
            reasons=("量程越界",),
        )
        assert r.ok() is False
        assert r.is_anomalous() is True


# ---------------------------------------------------------------------------
# QualityReport
# ---------------------------------------------------------------------------

class TestQualityReport:
    def _make_report(self) -> QualityReport:
        results = (
            QualityCheckResult(
                sensor_id="s1",
                observed_at=_NOW,
                grade=QualityGrade.GOOD,
                issues=frozenset(),
                reasons=(),
            ),
            QualityCheckResult(
                sensor_id="s2",
                observed_at=_NOW,
                grade=QualityGrade.BAD,
                issues=frozenset({QualityIssue.OUT_OF_RANGE}),
                reasons=("量程越界",),
            ),
            QualityCheckResult(
                sensor_id="s1",
                observed_at=_NOW + timedelta(seconds=60),
                grade=QualityGrade.DEGRADED,
                issues=frozenset({QualityIssue.NON_MONOTONIC}),
                reasons=("时间戳非单调",),
            ),
        )
        return QualityReport.build(
            equipment_id="e1", generated_at=_NOW, results=results
        )

    def test_counts(self) -> None:
        r = self._make_report()
        assert r.good_count == 1
        assert r.bad_count == 1
        assert r.degraded_count == 1
        assert r.size() == 3

    def test_filter_by_sensor(self) -> None:
        r = self._make_report()
        s1 = r.filter_by_sensor("s1")
        assert len(s1) == 2

    def test_filter_bad(self) -> None:
        r = self._make_report()
        bad = r.filter_bad()
        assert len(bad) == 1
        assert bad[0].grade == QualityGrade.BAD


# ---------------------------------------------------------------------------
# check_quality
# ---------------------------------------------------------------------------

class TestCheckQuality:
    def test_empty_batch(self) -> None:
        batch = _make_batch()
        report = check_quality(batch, (), _THRESHOLDS)
        assert report.size() == 0
        assert report.bad_count == 0

    def test_good_data(self) -> None:
        batch = _make_batch(_make_point(value=80.0))
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert report.size() == 1
        assert report.good_count == 1
        assert report.bad_count == 0

    def test_out_of_range(self) -> None:
        batch = _make_batch(_make_point(value=300.0))
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert report.bad_count == 1
        assert QualityIssue.OUT_OF_RANGE in report.results[0].issues

    def test_nan_value(self) -> None:
        batch = _make_batch(_make_point(value=float("nan")))
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert report.bad_count == 1
        assert QualityIssue.MISSING in report.results[0].issues

    def test_jump(self) -> None:
        points = (
            _make_point(sensor_id="s1", value=50.0, observed_at=_NOW),
            _make_point(sensor_id="s1", value=100.0, observed_at=_NOW + timedelta(seconds=60)),
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        # 量程 220, 跳变 50/220=0.227 > 0.1
        assert any(QualityIssue.JUMP in r.issues for r in report.results)

    def test_flatline(self) -> None:
        points = tuple(
            _make_point(
                sensor_id="s1",
                value=80.0,
                observed_at=_NOW + timedelta(seconds=60 * i),
            )
            for i in range(5)
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        # 连续 5 个相同值 > flatline_points=3
        assert any(QualityIssue.FLATLINE in r.issues for r in report.results)

    def test_non_monotonic(self) -> None:
        points = (
            _make_point(sensor_id="s1", value=50.0, observed_at=_NOW),
            _make_point(sensor_id="s1", value=55.0, observed_at=_NOW),  # 相同时间
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert any(QualityIssue.NON_MONOTONIC in r.issues for r in report.results)
        # 非单调应为 DEGRADED 而非 BAD
        for r in report.results:
            if QualityIssue.NON_MONOTONIC in r.issues:
                assert r.grade == QualityGrade.DEGRADED

    def test_unit_mismatch(self) -> None:
        batch = _make_batch(_make_point(value=80.0))
        sensor = _make_sensor("s1", unit="K")  # 单位不匹配
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert any(QualityIssue.UNIT_MISMATCH in r.issues for r in report.results)

    def test_mixed_issues(self) -> None:
        points = (
            _make_point(sensor_id="s1", value=300.0, observed_at=_NOW),  # 越界 → BAD
            _make_point(sensor_id="s1", value=80.0, observed_at=_NOW + timedelta(seconds=60)),  # 正常 → 但跳变率=1.0 也触发 JUMP → DEGRADED
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert report.bad_count == 1
        # 第二点因跳变率=1.0 也触发 JUMP → DEGRADED
        assert report.good_count + report.degraded_count == 1


# ---------------------------------------------------------------------------
# QualityRepository
# ---------------------------------------------------------------------------

class TestQualityRepository:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        return tmp_path / "test.db"

    def _init_db(self, db_path: Path) -> None:
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS data_quality (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    equipment_id TEXT NOT NULL,
                    sensor_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    grade TEXT NOT NULL,
                    reasons TEXT,
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    UNIQUE(equipment_id, sensor_id, observed_at)
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def test_save_and_get_latest(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = QualityRepository(db_path, _CLOCK)
        results = (
            QualityCheckResult(
                sensor_id="s1",
                observed_at=_NOW,
                grade=QualityGrade.GOOD,
                issues=frozenset(),
                reasons=(),
            ),
        )
        report = QualityReport.build(
            equipment_id="e1", generated_at=_NOW, results=results
        )
        repo.save(report)
        latest = repo.get_latest("e1", "s1")
        assert len(latest) == 1
        assert latest[0].grade == QualityGrade.GOOD

    def test_get_bad(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = QualityRepository(db_path, _CLOCK)
        results = (
            QualityCheckResult(
                sensor_id="s1",
                observed_at=_NOW,
                grade=QualityGrade.BAD,
                issues=frozenset({QualityIssue.OUT_OF_RANGE}),
                reasons=("量程越界",),
            ),
        )
        report = QualityReport.build(
            equipment_id="e1", generated_at=_NOW, results=results
        )
        repo.save(report)
        bad = repo.get_bad("e1")
        assert len(bad) == 1

    def test_empty_save(self, db_path: Path) -> None:
        repo = QualityRepository(db_path, _CLOCK)
        empty_report = QualityReport.build("e1", _NOW, ())
        repo.save(empty_report)  # 不应抛异常


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_single_point(self) -> None:
        batch = _make_batch(_make_point(value=80.0))
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert report.size() == 1

    def test_extreme_value(self) -> None:
        batch = _make_batch(_make_point(value=1e10))
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert report.bad_count == 1

    def test_inf_value(self) -> None:
        batch = _make_batch(_make_point(value=float("inf")))
        sensor = _make_sensor("s1")
        report = check_quality(batch, (sensor,), _THRESHOLDS)
        assert report.bad_count == 1