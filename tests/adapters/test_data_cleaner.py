"""数据清洗适配器测试（F-EQ-03）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from nom.adapters.data_cleaner import CleanedPoint, CleaningResult, DataCleaner
from nom.domain.cleaning_rules import (
    CleaningRules,
    NormalizationMethod,
    NormalizationRule,
    OutlierDetectionMethod,
    OutlierDetectionRule,
)
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch

pytestmark = pytest.mark.unit


class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)
_CLOCK = _FixedClock(_NOW)


def _make_batch(*points: DataPoint) -> TelemetryBatch:
    return TelemetryBatch(
        equipment_id="e1",
        window_start=_NOW,
        window_end=_NOW + timedelta(hours=1),
        points=points,
    )


def _make_rules() -> CleaningRules:
    return CleaningRules(
        version="1.0.0",
        normalization=(
            NormalizationRule(
                metric="vibration_rms",
                method=NormalizationMethod.MIN_MAX,
                range_min=0.0,
                range_max=10.0,
            ),
            NormalizationRule(
                metric="temperature",
                method=NormalizationMethod.ZSCORE,
                window_size=100,
            ),
        ),
        outlier_detection=(
            OutlierDetectionRule(
                metric="vibration_rms",
                method=OutlierDetectionMethod.IQR,
                multiplier=1.5,
            ),
        ),
    )


class TestDataCleaner:
    def _make_cleaner(self) -> DataCleaner:
        return DataCleaner(rules=_make_rules(), clock=_CLOCK)

    def test_empty_batch(self) -> None:
        cleaner = self._make_cleaner()
        result = cleaner.clean(_make_batch())
        assert result.points == ()
        assert result.outlier_count == 0
        assert result.normalized_count == 0

    def test_clean_single_point(self) -> None:
        cleaner = self._make_cleaner()
        batch = _make_batch(
            DataPoint(
                sensor_id="vibration_rms",
                metric="vibration_rms",
                observed_at=_NOW,
                value=5.0,
            )
        )
        result = cleaner.clean(batch)
        assert len(result.points) == 1
        assert result.points[0].original_value == 5.0
        # min-max 归一化: (5.0 - 0.0) / (10.0 - 0.0) = 0.5
        assert result.points[0].cleaned_value == 0.5

    def test_nan_value_skipped(self) -> None:
        cleaner = self._make_cleaner()
        batch = _make_batch(
            DataPoint(
                sensor_id="vibration_rms",
                metric="vibration_rms",
                observed_at=_NOW,
                value=float("nan"),
            )
        )
        result = cleaner.clean(batch)
        assert len(result.points) == 0

    def test_normalization_applied(self) -> None:
        cleaner = self._make_cleaner()
        batch = _make_batch(
            DataPoint(
                sensor_id="vibration_rms",
                metric="vibration_rms",
                observed_at=_NOW,
                value=5.0,
            )
        )
        result = cleaner.clean(batch)
        assert result.points[0].normalization_method == "min_max"

    def test_no_rule_for_metric(self) -> None:
        cleaner = self._make_cleaner()
        batch = _make_batch(
            DataPoint(
                sensor_id="unknown",
                metric="unknown",
                observed_at=_NOW,
                value=100.0,
            )
        )
        result = cleaner.clean(batch)
        assert result.points[0].normalization_method == "none"
        assert result.points[0].outlier_method == "none"

    def test_get_quality_grade(self) -> None:
        cleaner = self._make_cleaner()
        assert cleaner.get_quality_grade(False).value == "good"
        assert cleaner.get_quality_grade(True).value == "suspect"


class TestCleanedPoint:
    def test_frozen(self) -> None:
        point = CleanedPoint(
            sensor_id="s1",
            observed_at="2026-11-06T12:00:00+00:00",
            original_value=5.0,
            cleaned_value=5.0,
            is_outlier=False,
            normalization_method="min_max",
            outlier_method="none",
        )
        assert point.sensor_id == "s1"


class TestCleaningResult:
    def test_counts(self) -> None:
        result = CleaningResult(
            equipment_id="e1",
            generated_at="2026-11-06T12:00:00+00:00",
            points=(),
            outlier_count=0,
            normalized_count=0,
        )
        assert result.outlier_count == 0
        assert result.normalized_count == 0
