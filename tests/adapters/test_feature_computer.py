"""特征计算器适配器的单元测试（F-FEAT-01、C-DATA-02）。

覆盖：FeatureVector/FeatureSet/compute_features/recompute_features/FeatureRepository。
"""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nom.adapters.feature_computer import (
    FEATURE_VERSION,
    FeatureRepository,
    FeatureSet,
    FeatureVector,
    compute_features,
    recompute_features,
)
from nom.domain.config_schema import DiagnosisConfig
from nom.domain.entities import Sensor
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

_CONFIG = DiagnosisConfig(
    confidence=0.8,
    min_valid_sensors=1,
    health_weights=None,
)


def _make_sensor(
    sensor_id: str = "s1",
    **overrides,
) -> Sensor:
    defaults = {
        "equipment_id": "e1",
        "metric": "vibration_rms",
        "unit": "mm/s RMS",
        "range_min": 0.0,
        "range_max": 50.0,
        "sampling_interval_seconds": 60,
    }
    defaults.update(overrides)
    return Sensor(id=sensor_id, **defaults)


def _make_point(
    sensor_id: str = "s1",
    **overrides,
) -> DataPoint:
    defaults = {
        "metric": "vibration_rms",
        "observed_at": _NOW,
        "value": 5.0,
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
# FeatureVector
# ---------------------------------------------------------------------------

class TestFeatureVector:
    def test_construction(self) -> None:
        v = FeatureVector(
            observed_at=_NOW,
            values={"a": 1.0, "b": 2.0},
            feature_version="1.0.0",
        )
        assert v.values["a"] == 1.0

    def test_to_json_round_trip(self) -> None:
        v = FeatureVector(
            observed_at=_NOW,
            values={"z": 3.0, "a": 1.0},
            feature_version="1.0.0",
        )
        text = v.to_json()
        v2 = FeatureVector.from_json(text)
        assert v2.values["a"] == 1.0
        assert v2.values["z"] == 3.0
        assert v2.feature_version == "1.0.0"

    def test_to_json_sorted_keys(self) -> None:
        v = FeatureVector(
            observed_at=_NOW,
            values={"z": 3.0, "a": 1.0},
        )
        text = v.to_json()
        data = json.loads(text)
        keys = list(data["values"].keys())
        assert keys == ["a", "z"]

    def test_frozen(self) -> None:
        v = FeatureVector(observed_at=_NOW, values={})
        with pytest.raises((AttributeError, TypeError)):
            v.observed_at = _NOW  # frozen dataclass 阻止属性赋值


# ---------------------------------------------------------------------------
# FeatureSet
# ---------------------------------------------------------------------------

class TestFeatureSet:
    def test_empty(self) -> None:
        fs = FeatureSet.empty("e1")
        assert fs.equipment_id == "e1"
        assert fs.size() == 0

    def test_to_payload(self) -> None:
        v = FeatureVector(observed_at=_NOW, values={"a": 1.0})
        fs = FeatureSet(
            equipment_id="e1",
            observed_at=_NOW,
            feature_version="1.0.0",
            vectors=(v,),
            sensor_ids=("s1",),
            window_seconds=3600,
            sha256="a" * 64,
        )
        payload = fs.to_payload()
        assert "vectors" in payload
        assert payload["sensor_ids"] == ["s1"]

    def test_size(self) -> None:
        v = FeatureVector(observed_at=_NOW, values={})
        fs = FeatureSet(
            equipment_id="e1",
            observed_at=_NOW,
            feature_version="1.0.0",
            vectors=(v, v),
            sensor_ids=("s1", "s2"),
            window_seconds=3600,
            sha256="a" * 64,
        )
        assert fs.size() == 2


# ---------------------------------------------------------------------------
# compute_features
# ---------------------------------------------------------------------------

class TestComputeFeatures:
    def test_empty_batch(self) -> None:
        batch = _make_batch()
        fs = compute_features(batch, (), _CONFIG)
        assert fs.size() == 0
        assert fs.equipment_id == "e1"

    def test_single_point(self) -> None:
        batch = _make_batch(_make_point(value=5.0))
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        assert fs.size() == 1
        assert fs.feature_version == FEATURE_VERSION

    def test_multiple_points(self) -> None:
        points = tuple(
            _make_point(value=5.0 + i, observed_at=_NOW + timedelta(seconds=60 * i))
            for i in range(10)
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        assert "vibration_rms_mean" in vec.values
        # 均值应为 5+0+1+...+9 / 10 = 9.5
        assert abs(vec.values["vibration_rms_mean"] - 9.5) < 0.1

    def test_feature_names(self) -> None:
        points = tuple(
            _make_point(value=float(i), observed_at=_NOW + timedelta(seconds=i))
            for i in range(10)
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        expected_stats = [
            "mean",
            "std",
            "min",
            "max",
            "p5",
            "p25",
            "p50",
            "p75",
            "p95",
            "rms",
            "trend",
            "kurtosis",
            "skewness",
        ]
        for stat in expected_stats:
            assert f"vibration_rms_{stat}" in vec.values

    def test_rms(self) -> None:
        points = tuple(_make_point(value=v) for v in [3.0, 4.0])
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        # RMS = sqrt((9+16)/2) = sqrt(12.5) ≈ 3.535
        assert abs(vec.values["vibration_rms_rms"] - 3.535) < 0.01

    def test_trend_positive(self) -> None:
        points = tuple(
            _make_point(value=float(i), observed_at=_NOW + timedelta(seconds=i))
            for i in range(10)
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        # 斜率应为 1.0
        assert vec.values["vibration_rms_trend"] > 0.9

    def test_trend_negative(self) -> None:
        points = tuple(
            _make_point(value=float(10 - i), observed_at=_NOW + timedelta(seconds=i))
            for i in range(10)
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        assert vec.values["vibration_rms_trend"] < -0.9

    def test_nan_handled(self) -> None:
        points = (
            _make_point(value=5.0),
            _make_point(value=float("nan")),
            _make_point(value=10.0),
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        # NaN 被过滤，只剩 5.0 和 10.0
        assert abs(vec.values["vibration_rms_mean"] - 7.5) < 0.1

    def test_sha256_computed(self) -> None:
        batch = _make_batch(_make_point(value=5.0))
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        assert len(fs.sha256) == 64
        assert all(c in "0123456789abcdef" for c in fs.sha256)


# ---------------------------------------------------------------------------
# recompute_features
# ---------------------------------------------------------------------------

class TestRecomputeFeatures:
    def test_version_unchanged(self) -> None:
        batch = _make_batch(_make_point(value=5.0))
        sensor = _make_sensor("s1")
        old = compute_features(batch, (sensor,), _CONFIG)
        new = recompute_features(old, batch, _CONFIG)
        assert new.feature_version == old.feature_version

    def test_version_upgraded(self) -> None:
        batch = _make_batch(_make_point(value=5.0))
        sensor = _make_sensor("s1")
        old = FeatureSet.empty("e1")
        new = recompute_features(old, batch, _CONFIG)
        assert new.feature_version == FEATURE_VERSION


# ---------------------------------------------------------------------------
# FeatureRepository
# ---------------------------------------------------------------------------

class TestFeatureRepository:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        return tmp_path / "test.db"

    def _init_db(self, db_path: Path) -> None:
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feature_set (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    equipment_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    feature_version TEXT NOT NULL,
                    payload TEXT,
                    sha256 TEXT,
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    UNIQUE(equipment_id, observed_at)
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def test_save_and_get(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = FeatureRepository(db_path, _CLOCK)
        v = FeatureVector(observed_at=_NOW, values={"a": 1.0})
        fs = FeatureSet(
            equipment_id="e1",
            observed_at=_NOW,
            feature_version="1.0.0",
            vectors=(v,),
            sensor_ids=("s1",),
            window_seconds=3600,
            sha256="a" * 64,
        )
        repo.save(fs)
        retrieved = repo.get("e1", _NOW)
        assert retrieved is not None
        assert retrieved.equipment_id == "e1"

    def test_get_latest(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = FeatureRepository(db_path, _CLOCK)
        v = FeatureVector(observed_at=_NOW, values={"a": 1.0})
        fs = FeatureSet(
            equipment_id="e1",
            observed_at=_NOW,
            feature_version="1.0.0",
            vectors=(v,),
            sensor_ids=("s1",),
            window_seconds=3600,
            sha256="a" * 64,
        )
        repo.save(fs)
        latest = repo.get_latest("e1")
        assert len(latest) == 1

    def test_get_version_history(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = FeatureRepository(db_path, _CLOCK)
        v = FeatureVector(observed_at=_NOW, values={"a": 1.0})
        fs = FeatureSet(
            equipment_id="e1",
            observed_at=_NOW,
            feature_version="1.0.0",
            vectors=(v,),
            sensor_ids=("s1",),
            window_seconds=3600,
            sha256="a" * 64,
        )
        repo.save(fs)
        versions = repo.get_version_history("e1")
        assert "1.0.0" in versions

    def test_empty_save(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = FeatureRepository(db_path, _CLOCK)
        empty_fs = FeatureSet.empty("e1")
        repo.save(empty_fs)  # 不应抛异常


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_negative_values(self) -> None:
        points = tuple(_make_point(value=-float(i)) for i in range(10))
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        assert vec.values["vibration_rms_min"] < 0

    def test_extreme_values(self) -> None:
        points = tuple(_make_point(value=1e10) for _ in range(5))
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        assert vec.values["vibration_rms_mean"] > 1e9

    def test_inf_values(self) -> None:
        points = (
            _make_point(value=5.0),
            _make_point(value=float("inf")),
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        # inf 被过滤，只剩 5.0
        assert abs(vec.values["vibration_rms_mean"] - 5.0) < 0.1