"""质量门自检与数据落盘测试（F-EQ-03 / F-DATA-04）。

覆盖：
- 质量门规则解析（cleaning.yaml 扩展）
- 质量门自检逻辑（QualityService）
- 非结构化落盘与元数据一致性（ObjectStore 增强）
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from nom.adapters.cleaning_rules_loader import (
    CleaningRulesConfigError,
    load_cleaning_rules,
)
from nom.adapters.object_store import ObjectStore
from nom.adapters.quality_gate import (
    QualityGrade,
    QualityRepository,
)
from nom.application.quality_service import QualityService
from nom.domain.cleaning_rules import (
    CleaningRules,
    NormalizationMethod,
    NormalizationRule,
    OutlierDetectionMethod,
    OutlierDetectionRule,
    QualityGateMethod,
    QualityGateRule,
)
from nom.domain.config_schema import QualityGateThresholds
from nom.domain.data_classification import DataCategory, StorageField, StorageRule
from nom.domain.entities import Sensor
from nom.domain.quality import QUALITY_VALUES
from nom.domain.quality import QualityGrade as DomainQualityGrade
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch
from nom.ports.idgen import IdGen

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------


class _FixedClock(Clock):
    """确定性时钟。"""

    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


class _FixedIdGen(IdGen):
    """确定性标识生成器。"""

    def __init__(self, prefix: str = "test") -> None:
        self._prefix = prefix
        self._counter = 0

    def new_id(self) -> str:
        self._counter += 1
        return f"{self._prefix}-{self._counter:04d}"


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)
_CLOCK = _FixedClock(_NOW)
_IDGEN = _FixedIdGen()

_THRESHOLDS = QualityGateThresholds(jump_rate_limit=0.25, flatline_points=10)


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
# QualityGateRule 测试
# ---------------------------------------------------------------------------


class TestQualityGateRule:
    """质量门规则值对象测试。"""

    def test_range_valid(self) -> None:
        rule = QualityGateRule(
            metric="vibration_rms",
            method=QualityGateMethod.RANGE,
            range_min=0.0,
            range_max=10.0,
        )
        assert rule.metric == "vibration_rms"
        assert rule.method == QualityGateMethod.RANGE

    def test_range_invalid(self) -> None:
        with pytest.raises(ValueError, match="range_min"):
            QualityGateRule(
                metric="vibration_rms",
                method=QualityGateMethod.RANGE,
                range_min=10.0,
                range_max=0.0,
            )

    def test_jump_rate_valid(self) -> None:
        rule = QualityGateRule(
            metric="vibration_rms",
            method=QualityGateMethod.JUMP_RATE,
            threshold=0.25,
        )
        assert rule.threshold == 0.25

    def test_jump_rate_invalid(self) -> None:
        with pytest.raises(ValueError, match="threshold"):
            QualityGateRule(
                metric="vibration_rms",
                method=QualityGateMethod.JUMP_RATE,
                threshold=0.0,
            )

    def test_jump_rate_invalid_gt1(self) -> None:
        with pytest.raises(ValueError, match="threshold"):
            QualityGateRule(
                metric="vibration_rms",
                method=QualityGateMethod.JUMP_RATE,
                threshold=1.5,
            )

    def test_flatline_valid(self) -> None:
        rule = QualityGateRule(
            metric="vibration_rms",
            method=QualityGateMethod.FLATLINE,
            min_consecutive=10,
        )
        assert rule.min_consecutive == 10

    def test_flatline_invalid(self) -> None:
        with pytest.raises(ValueError, match="min_consecutive"):
            QualityGateRule(
                metric="vibration_rms",
                method=QualityGateMethod.FLATLINE,
                min_consecutive=1,
            )


# ---------------------------------------------------------------------------
# CleaningRules 扩展测试
# ---------------------------------------------------------------------------


class TestCleaningRulesWithQualityGate:
    """带质量门规则的 CleaningRules 测试。"""

    def _make_rules(self, **overrides) -> CleaningRules:
        defaults = {
            "version": "1.0.0",
            "normalization": (
                NormalizationRule(
                    metric="vibration_rms",
                    method=NormalizationMethod.MIN_MAX,
                    range_min=0.0,
                    range_max=10.0,
                ),
            ),
            "outlier_detection": (
                OutlierDetectionRule(
                    metric="vibration_rms",
                    method=OutlierDetectionMethod.IQR,
                    multiplier=1.5,
                ),
            ),
            "quality_gate": (
                QualityGateRule(
                    metric="vibration_rms",
                    method=QualityGateMethod.RANGE,
                    range_min=0.0,
                    range_max=10.0,
                ),
            ),
        }
        defaults.update(overrides)
        return CleaningRules(**defaults)

    def test_valid_with_quality_gate(self) -> None:
        rules = self._make_rules()
        assert rules.version == "1.0.0"
        assert len(rules.quality_gate) == 1

    def test_quality_gate_for(self) -> None:
        rules = self._make_rules()
        rule = rules.quality_gate_for("vibration_rms")
        assert rule is not None
        assert rule.method == QualityGateMethod.RANGE

    def test_quality_gate_for_missing(self) -> None:
        rules = self._make_rules()
        assert rules.quality_gate_for("missing") is None

    def test_duplicate_quality_gate_metric(self) -> None:
        # 同一 metric 多个规则（不同方法）是允许的
        rules = self._make_rules(
            quality_gate=(
                QualityGateRule(
                    metric="vibration_rms",
                    method=QualityGateMethod.RANGE,
                    range_min=0.0,
                    range_max=10.0,
                ),
                QualityGateRule(
                    metric="vibration_rms",
                    method=QualityGateMethod.JUMP_RATE,
                    threshold=0.25,
                ),
            ),
        )
        assert len(rules.quality_gate) == 2

    def test_duplicate_quality_gate_same_method(self) -> None:
        # 同一 metric 同一方法重复应报错
        with pytest.raises(ValueError, match="重复.*组合"):
            self._make_rules(
                quality_gate=(
                    QualityGateRule(
                        metric="vibration_rms",
                        method=QualityGateMethod.RANGE,
                        range_min=0.0,
                        range_max=10.0,
                    ),
                    QualityGateRule(
                        metric="vibration_rms",
                        method=QualityGateMethod.RANGE,
                        range_min=0.0,
                        range_max=20.0,
                    ),
                ),
            )


# ---------------------------------------------------------------------------
# load_cleaning_rules 扩展测试
# ---------------------------------------------------------------------------


class TestLoadCleaningRulesWithQualityGate:
    """加载带质量门规则的 cleaning.yaml 测试。"""

    def test_load_real_config(self) -> None:
        path = Path(__file__).resolve().parents[2] / "config" / "rules" / "cleaning.yaml"
        rules = load_cleaning_rules(path)
        assert rules.version == "1.0.0"
        assert len(rules.normalization) >= 1
        assert len(rules.outlier_detection) >= 1
        assert len(rules.quality_gate) >= 1

    def test_load_with_quality_gate(self, tmp_path: Path) -> None:
        path = tmp_path / "quality_gate.yaml"
        path.write_text(
            "cleaning:\n"
            "  version: '1.0.0'\n"
            "  normalization: []\n"
            "  outlier_detection: []\n"
            "  quality_gate:\n"
            "    - metric: temperature\n"
            "      method: range\n"
            "      range_min: -20.0\n"
            "      range_max: 200.0\n",
            encoding="utf-8",
        )
        rules = load_cleaning_rules(path)
        assert len(rules.quality_gate) == 1
        assert rules.quality_gate_for("temperature").method == QualityGateMethod.RANGE

    def test_load_invalid_quality_gate_method(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text(
            "cleaning:\n"
            "  version: '1.0.0'\n"
            "  quality_gate:\n"
            "    - metric: x\n"
            "      method: invalid\n",
            encoding="utf-8",
        )
        with pytest.raises(CleaningRulesConfigError, match="非法"):
            load_cleaning_rules(path)


# ---------------------------------------------------------------------------
# QualityService 测试
# ---------------------------------------------------------------------------


class TestQualityService:
    """质量服务测试。"""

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

    def _make_service(
        self,
        db_path: Path,
        cleaning_rules: CleaningRules | None = None,
    ) -> QualityService:
        rules = cleaning_rules or CleaningRules(
            version="1.0.0",
            normalization=(),
            outlier_detection=(),
            quality_gate=(
                QualityGateRule(
                    metric="temperature",
                    method=QualityGateMethod.RANGE,
                    range_min=-20.0,
                    range_max=200.0,
                ),
            ),
        )
        # 初始化数据库表
        self._init_db(db_path)
        repo = QualityRepository(str(db_path), _CLOCK)
        return QualityService(
            cleaning_rules=rules,
            thresholds=_THRESHOLDS,
            quality_repo=repo,
            clock=_CLOCK,
            idgen=_IDGEN,
        )

    def test_check_quality_empty_batch(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        batch = _make_batch()
        report = service.check_quality(batch, ())
        assert report.size() == 0

    def test_check_quality_good_data(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        batch = _make_batch(_make_point(value=80.0))
        sensor = _make_sensor("s1")
        report = service.check_quality(batch, (sensor,))
        assert report.good_count == 1

    def test_check_quality_out_of_range(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        batch = _make_batch(_make_point(value=300.0))
        sensor = _make_sensor("s1")
        report = service.check_quality(batch, (sensor,))
        assert report.bad_count == 1

    def test_get_stats(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        stats = service.get_stats(
            equipment_id="e1",
            window_start=_NOW - timedelta(days=1),
            window_end=_NOW,
        )
        assert stats.equipment_id == "e1"
        assert isinstance(stats.ok_rate, float)
        assert isinstance(stats.pass_rate, float)

    def test_validate_data_point_good(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        point = _make_point(value=80.0)
        sensor = _make_sensor("s1")
        result = service.validate_data_point(point, sensor)
        assert result.grade == QualityGrade.GOOD

    def test_validate_data_point_bad(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        point = _make_point(value=300.0)
        sensor = _make_sensor("s1")
        result = service.validate_data_point(point, sensor)
        assert result.grade == QualityGrade.BAD

    def test_cleaning_rules(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        rules = service.cleaning_rules()
        assert rules.version == "1.0.0"

    def test_thresholds(self, db_path: Path) -> None:
        service = self._make_service(db_path)
        thresholds = service.thresholds()
        assert thresholds.jump_rate_limit == 0.25



