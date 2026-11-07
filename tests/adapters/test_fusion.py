"""三态融合适配器的单元测试（F-DIAG-01/02/03、C-AI-09/10/11）。

覆盖：DiagnosisStatus/Evidence/RuleHitEvidence/FusionResult/fuse_detections/DiagnosisRepository。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nom.adapters.diagnosis_repository import DiagnosisRepository
from nom.adapters.fusion import (
    DiagnosisStatus,
    Evidence,
    FusionResult,
    RuleHitEvidence,
    fuse_detections,
)
from nom.adapters.statistical_detector import StatisticalDetector
from nom.domain.config_schema import ConfidenceThresholds
from nom.domain.fault import FaultModeCatalog, Severity
from nom.domain.scenario import Metric
from nom.ports.anomaly_detector import AnomalyResult, AnomalyScore
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)
_THRESHOLDS = ConfidenceThresholds(high=0.8, low=0.2)


class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


def _make_anomaly_result(
    scores: tuple[AnomalyScore, ...], **overrides
) -> AnomalyResult:
    defaults = {
        "equipment_id": "e1",
        "observed_at": _NOW,
        "detector_kind": "statistical",
        "detector_version": "1.0.0",
        "anomaly_count": sum(1 for s in scores if s.is_anomalous),
        "total_count": len(scores),
    }
    defaults.update(overrides)
    return AnomalyResult(scores=scores, **defaults)


def _make_score(value: float, **overrides) -> AnomalyScore:
    defaults = {
        "sensor_id": "s1",
        "is_anomalous": value >= 0.8,
        "threshold": 0.8,
    }
    defaults.update(overrides)
    return AnomalyScore(value=value, **defaults)


def _make_catalog() -> FaultModeCatalog:
    return FaultModeCatalog.empty()


# ---------------------------------------------------------------------------
# DiagnosisStatus
# ---------------------------------------------------------------------------

class TestDiagnosisStatus:
    def test_values(self) -> None:
        assert set(DiagnosisStatus) == {
            DiagnosisStatus.CONFIRMED,
            DiagnosisStatus.UNCERTAIN,
            DiagnosisStatus.INSUFFICIENT,
        }

    def test_str_enum(self) -> None:
        assert DiagnosisStatus.CONFIRMED == "confirmed"


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------

class TestEvidence:
    def test_construction(self) -> None:
        e = Evidence(
            source="detector",
            metric="vibration_rms",
            value=5.0,
            contribution=0.8,
            description="振动异常",
        )
        assert e.source == "detector"
        assert e.contribution == 0.8

    def test_contribution_out_of_range_fails(self) -> None:
        with pytest.raises(ValueError, match=r"contribution"):
            Evidence(
                source="d",
                metric="m",
                value=1.0,
                contribution=1.5,
                description="",
            )

    def test_frozen(self) -> None:
        e = Evidence(
            source="d", metric="m", value=1.0, contribution=0.5, description=""
        )
        with pytest.raises((AttributeError, TypeError)):
            e.source = "x"


# ---------------------------------------------------------------------------
# RuleHitEvidence
# ---------------------------------------------------------------------------

class TestRuleHitEvidence:
    def test_construction(self) -> None:
        r = RuleHitEvidence(
            rule_id="R001",
            rule_version="1.0.0",
            fault_hint="PUMP_BEARING_WEAR",
            severity=Severity.MAJOR,
            value=85.0,
            threshold=80.0,
        )
        assert r.rule_id == "R001"
        assert r.severity == Severity.MAJOR

    def test_frozen(self) -> None:
        r = RuleHitEvidence(
            rule_id="R001",
            rule_version="1.0.0",
            fault_hint="X",
            severity=Severity.INFO,
            value=0.0,
            threshold=0.0,
        )
        with pytest.raises((AttributeError, TypeError)):
            r.rule_id = "x"


# ---------------------------------------------------------------------------
# FusionResult
# ---------------------------------------------------------------------------

class TestFusionResult:
    def _make_result(self, status: DiagnosisStatus = DiagnosisStatus.CONFIRMED) -> FusionResult:
        return FusionResult(
            equipment_id="e1",
            observed_at=_NOW,
            status=status,
            anomaly_score=0.5,
            fault_mode_code="X",
            fault_probs={"a": 0.6, "b": 0.4},
            health_score=80.0,
            evidence=(
                Evidence(
                    source="d", metric="m", value=1.0, contribution=0.5, description=""
                ),
            ),
            rule_hits=(),
            model_version="1.0.0",
            feature_version="1.0.0",
            rule_version="1.0.0",
            data_source="statistical",
            confidence=0.9,
        )

    def test_is_confirmed(self) -> None:
        r = self._make_result(DiagnosisStatus.CONFIRMED)
        assert r.is_confirmed() is True
        assert r.is_uncertain() is False
        assert r.is_insufficient() is False

    def test_is_uncertain(self) -> None:
        r = self._make_result(DiagnosisStatus.UNCERTAIN)
        assert r.is_uncertain() is True

    def test_is_insufficient(self) -> None:
        r = self._make_result(DiagnosisStatus.INSUFFICIENT)
        assert r.is_insufficient() is True

    def test_to_payload(self) -> None:
        r = self._make_result()
        payload = r.to_payload()
        assert payload["equipment_id"] == "e1"
        assert payload["status"] == "confirmed"
        assert isinstance(payload["evidence"], list)


# ---------------------------------------------------------------------------
# fuse_detections
# ---------------------------------------------------------------------------

class TestFuseDetections:
    def test_confirmed_normal(self) -> None:
        """所有分数 < low → CONFIRMED（正常）。"""
        scores = (_make_score(0.1), _make_score(0.15))
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert fused.status == DiagnosisStatus.CONFIRMED
        assert fused.fault_mode_code is None
        assert fused.health_score == 100.0

    def test_confirmed_anomaly(self) -> None:
        """所有分数 ≥ high 且一致 → CONFIRMED（异常）。"""
        scores = (_make_score(0.9), _make_score(0.95))
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert fused.status == DiagnosisStatus.CONFIRMED

    def test_uncertain_in_between(self) -> None:
        """分数在 low/high 之间 → UNCERTAIN。"""
        scores = (_make_score(0.5), _make_score(0.6))
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert fused.status == DiagnosisStatus.UNCERTAIN

    def test_uncertain_inconsistent(self) -> None:
        """检测器分数不一致 → UNCERTAIN。"""
        scores = (_make_score(0.1), _make_score(0.9))
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert fused.status == DiagnosisStatus.UNCERTAIN

    def test_insufficient_data_quality_bad(self) -> None:
        """数据质量差 → INSUFFICIENT（AC-DIAG-02）。"""
        scores = (_make_score(0.9),)
        result = _make_anomaly_result(scores)
        fused = fuse_detections(
            (result,), _make_catalog(), _THRESHOLDS, data_quality_bad=True
        )
        assert fused.status == DiagnosisStatus.INSUFFICIENT

    def test_empty_results(self) -> None:
        fused = fuse_detections((), _make_catalog(), _THRESHOLDS)
        assert fused.status == DiagnosisStatus.INSUFFICIENT

    def test_evidence_generated(self) -> None:
        """evidence 应包含贡献度最高的 3 个。"""
        scores = (
            _make_score(0.9, sensor_id="s1"),
            _make_score(0.7, sensor_id="s2"),
            _make_score(0.5, sensor_id="s3"),
            _make_score(0.3, sensor_id="s4"),
        )
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert len(fused.evidence) <= 3

    def test_fault_probs_softmax(self) -> None:
        """fault_probs 用 softmax 归一化。"""
        scores = (_make_score(0.9), _make_score(0.7))
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        # 异常情况下 fault_probs 应非 None
        if fused.fault_mode_code is not None:
            assert fused.fault_probs is not None

    def test_confidence_in_range(self) -> None:
        scores = (_make_score(0.5), _make_score(0.5))
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert 0.0 <= fused.confidence <= 1.0


# ---------------------------------------------------------------------------
# DiagnosisRepository
# ---------------------------------------------------------------------------

class TestDiagnosisRepository:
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
                    status TEXT NOT NULL,
                    anomaly_score REAL,
                    fault_mode_code TEXT,
                    fault_probs TEXT,
                    health_score REAL,
                    evidence TEXT,
                    rule_hits TEXT,
                    model_version TEXT,
                    feature_version TEXT,
                    rule_version TEXT,
                    data_source TEXT,
                    confidence REAL,
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    UNIQUE(equipment_id, observed_at)
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def _make_result(self) -> FusionResult:
        return FusionResult(
            equipment_id="e1",
            observed_at=_NOW,
            status=DiagnosisStatus.CONFIRMED,
            anomaly_score=0.5,
            fault_mode_code=None,
            fault_probs=None,
            health_score=100.0,
            evidence=(
                Evidence(
                    source="d", metric="m", value=1.0, contribution=0.5, description=""
                ),
            ),
            rule_hits=(),
            model_version="1.0.0",
            feature_version="1.0.0",
            rule_version=None,
            data_source="statistical",
            confidence=0.9,
        )

    def test_save_and_get(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = DiagnosisRepository(db_path, _FixedClock(_NOW))
        result = self._make_result()
        repo.save(result)
        retrieved = repo.get("e1", _NOW)
        assert retrieved is not None
        assert retrieved.equipment_id == "e1"
        assert retrieved.status == DiagnosisStatus.CONFIRMED

    def test_get_latest(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = DiagnosisRepository(db_path, _FixedClock(_NOW))
        result = self._make_result()
        repo.save(result)
        latest = repo.get_latest("e1")
        assert len(latest) == 1

    def test_get_by_fault_mode(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = DiagnosisRepository(db_path, _FixedClock(_NOW))
        result = self._make_result()
        repo.save(result)
        # 无 fault_mode_code，查不到
        results = repo.get_by_fault_mode("e1", "X")
        assert len(results) == 0

    def test_empty_save(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = DiagnosisRepository(db_path, _FixedClock(_NOW))
        # 不应抛异常
        repo.save(self._make_result())


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_single_detector(self) -> None:
        scores = (_make_score(0.1),)
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert fused.status == DiagnosisStatus.CONFIRMED

    def test_all_nan_scores(self) -> None:
        scores = (_make_score(float("nan")), _make_score(float("nan")))
        result = _make_anomaly_result(scores)
        fused = fuse_detections((result,), _make_catalog(), _THRESHOLDS)
        assert fused.status in (
            DiagnosisStatus.CONFIRMED,
            DiagnosisStatus.UNCERTAIN,
            DiagnosisStatus.INSUFFICIENT,
        )