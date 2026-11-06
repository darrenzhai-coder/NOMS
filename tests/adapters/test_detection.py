"""检测多轨适配器的单元测试（F-DET-01、C-AI-01/07/08）。

覆盖：StatisticalDetector/EnsembleDetector/DetectionReport/EvaluationReport/evaluate_detector。
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

import pytest

from nom.adapters.detection_report import (
    DetectionReport,
    EvaluationReport,
    evaluate_detector,
)
from nom.adapters.ensemble_detector import EnsembleDetector
from nom.adapters.statistical_detector import StatisticalDetector
from nom.domain.config_schema import ConfidenceThresholds
from nom.ports.anomaly_detector import (
    AnomalyResult,
    AnomalyScore,
    DetectorKind,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)
_THRESHOLDS = ConfidenceThresholds(high=0.8, low=0.2)


def _make_features(n: int = 10) -> tuple[dict[str, float], ...]:
    """生成 n 个正常特征向量。"""
    return tuple(
        {"feature_a": float(i), "feature_b": float(i * 2)}
        for i in range(n)
    )


def _make_anomaly_features(n: int = 10) -> tuple[dict[str, float], ...]:
    """生成含异常的特征向量。"""
    features = list(_make_features(n))
    # 添加一个极端异常值
    features.append({"feature_a": 1000.0, "feature_b": 2000.0})
    return tuple(features)


# ---------------------------------------------------------------------------
# StatisticalDetector
# ---------------------------------------------------------------------------

class TestStatisticalDetector:
    def test_kind_and_version(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        assert d.kind == DetectorKind.STATISTICAL
        assert d.version == "1.0.0"

    def test_is_trained(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        assert d.is_trained is True

    def test_predict_normal(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = _make_features(5)
        scores = d.predict(features)
        assert len(scores) == 5
        for s in scores:
            assert 0.0 <= s.value <= 1.0
            assert s.is_anomalous is False  # 正常数据不应被标记为异常

    def test_predict_anomaly(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = _make_anomaly_features(5)
        scores = d.predict(features)
        assert len(scores) == 6  # 5 正常 + 1 异常
        # 最后一个应为异常
        assert scores[-1].is_anomalous is True

    def test_empty_features(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        scores = d.predict(())
        assert scores == ()

    def test_nan_handled(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = ({"a": float("nan")}, {"a": 1.0})
        scores = d.predict(features)
        assert len(scores) == 2

    def test_evaluate(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = _make_anomaly_features(5)
        labels = (False, False, False, False, False, True)
        metrics = d.evaluate(features, labels)
        assert "precision" in metrics
        assert "recall" in metrics
        assert "f1" in metrics
        assert "auc_roc" in metrics

    def test_evaluate_empty(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        metrics = d.evaluate((), ())
        assert metrics["precision"] == 0.0

    def test_fit(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        d.fit(_make_features(5))  # 不应抛异常

    def test_close(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        d.close()  # 不应抛异常


# ---------------------------------------------------------------------------
# EnsembleDetector
# ---------------------------------------------------------------------------

class TestEnsembleDetector:
    def _make_ensemble(self, fusion: str = "weighted") -> EnsembleDetector:
        d1 = StatisticalDetector(_THRESHOLDS)
        d2 = StatisticalDetector(_THRESHOLDS)
        return EnsembleDetector((d1, d2), fusion=fusion)

    def test_kind_and_version(self) -> None:
        ens = self._make_ensemble()
        assert ens.kind == DetectorKind.ENSEMBLE
        assert "ensemble" in ens.version

    def test_is_trained(self) -> None:
        ens = self._make_ensemble()
        assert ens.is_trained is True

    def test_predict_weighted(self) -> None:
        ens = self._make_ensemble("weighted")
        features = _make_features(5)
        scores = ens.predict(features)
        assert len(scores) == 5

    def test_predict_majority(self) -> None:
        ens = self._make_ensemble("majority")
        features = _make_features(5)
        scores = ens.predict(features)
        assert len(scores) == 5

    def test_predict_max(self) -> None:
        ens = self._make_ensemble("max")
        features = _make_features(5)
        scores = ens.predict(features)
        assert len(scores) == 5

    def test_empty_features(self) -> None:
        ens = self._make_ensemble()
        scores = ens.predict(())
        assert scores == ()

    def test_evaluate(self) -> None:
        ens = self._make_ensemble()
        features = _make_anomaly_features(5)
        labels = (False, False, False, False, False, True)
        metrics = ens.evaluate(features, labels)
        assert "precision" in metrics

    def test_fit(self) -> None:
        ens = self._make_ensemble()
        ens.fit(_make_features(5))  # 不应抛异常

    def test_close(self) -> None:
        ens = self._make_ensemble()
        ens.close()  # 不应抛异常

    def test_empty_detectors_raises(self) -> None:
        with pytest.raises(ValueError, match="detectors 不能为空"):
            EnsembleDetector(())


# ---------------------------------------------------------------------------
# DetectionReport
# ---------------------------------------------------------------------------

class TestDetectionReport:
    def test_construction(self) -> None:
        scores = (
            AnomalyScore(sensor_id="s1", value=0.9, is_anomalous=True, threshold=0.8),
            AnomalyScore(sensor_id="s2", value=0.3, is_anomalous=False, threshold=0.8),
        )
        result = AnomalyResult(
            equipment_id="e1",
            observed_at=_NOW,
            detector_kind="statistical",
            detector_version="1.0.0",
            scores=scores,
            anomaly_count=1,
            total_count=2,
        )
        report = DetectionReport(
            equipment_id="e1",
            observed_at=_NOW,
            detector_kind="statistical",
            detector_version="1.0.0",
            results=(result,),
            anomaly_rate=0.5,
            generated_at=_NOW,
        )
        assert report.anomaly_rate == 0.5

    def test_anomalous_sensors(self) -> None:
        scores = (
            AnomalyScore(sensor_id="s1", value=0.9, is_anomalous=True, threshold=0.8),
            AnomalyScore(sensor_id="s2", value=0.3, is_anomalous=False, threshold=0.8),
        )
        result = AnomalyResult(
            equipment_id="e1",
            observed_at=_NOW,
            detector_kind="statistical",
            detector_version="1.0.0",
            scores=scores,
            anomaly_count=1,
            total_count=2,
        )
        report = DetectionReport(
            equipment_id="e1",
            observed_at=_NOW,
            detector_kind="statistical",
            detector_version="1.0.0",
            results=(result,),
            anomaly_rate=0.5,
            generated_at=_NOW,
        )
        sensors = report.anomalous_sensors()
        assert "s1" in sensors
        assert "s2" not in sensors

    def test_to_payload(self) -> None:
        scores = (
            AnomalyScore(sensor_id="s1", value=0.9, is_anomalous=True, threshold=0.8),
        )
        result = AnomalyResult(
            equipment_id="e1",
            observed_at=_NOW,
            detector_kind="statistical",
            detector_version="1.0.0",
            scores=scores,
            anomaly_count=1,
            total_count=1,
        )
        report = DetectionReport(
            equipment_id="e1",
            observed_at=_NOW,
            detector_kind="statistical",
            detector_version="1.0.0",
            results=(result,),
            anomaly_rate=1.0,
            generated_at=_NOW,
        )
        payload = report.to_payload()
        assert payload["equipment_id"] == "e1"
        assert payload["anomaly_count"] == 1


# ---------------------------------------------------------------------------
# EvaluationReport
# ---------------------------------------------------------------------------

class TestEvaluationReport:
    def test_construction(self) -> None:
        report = EvaluationReport(
            detector_kind="statistical",
            detector_version="1.0.0",
            precision=0.8,
            recall=0.9,
            f1=0.85,
            auc_roc=0.88,
            lead_time_hours=2.5,
            rul_mae=10.0,
            total_samples=100,
            anomaly_samples=20,
            generated_at=_NOW,
        )
        assert report.precision == 0.8
        assert report.recall == 0.9

    def test_to_payload(self) -> None:
        report = EvaluationReport(
            detector_kind="statistical",
            detector_version="1.0.0",
            precision=0.8,
            recall=0.9,
            f1=0.85,
            auc_roc=0.88,
            lead_time_hours=2.5,
            rul_mae=10.0,
            total_samples=100,
            anomaly_samples=20,
            generated_at=_NOW,
        )
        payload = report.to_payload()
        assert payload["precision"] == 0.8
        assert payload["lead_time_hours"] == 2.5


# ---------------------------------------------------------------------------
# evaluate_detector
# ---------------------------------------------------------------------------

class TestEvaluateDetector:
    def test_normal_evaluation(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = _make_anomaly_features(5)
        labels = (False, False, False, False, False, True)
        report = evaluate_detector(d, features, labels)
        assert report.total_samples == 6
        assert report.anomaly_samples == 1

    def test_empty_features(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        report = evaluate_detector(d, (), ())
        assert report.total_samples == 0

    def test_with_lead_times(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = _make_features(3)
        labels = (False, True, False)
        lead_times = (None, 2.5, 1.0)
        report = evaluate_detector(d, features, labels, lead_times=lead_times)
        assert report.lead_time_hours is not None
        assert report.lead_time_hours > 0

    def test_with_rul_errors(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = _make_features(3)
        labels = (False, True, False)
        rul_errors = (10.0, 5.0, 8.0)
        report = evaluate_detector(d, features, labels, rul_errors=rul_errors)
        assert report.rul_mae is not None
        assert report.rul_mae == 7.666666666666667


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_single_point(self) -> None:
        d = StatisticalDetector(_THRESHOLDS)
        features = ({"a": 1.0},)
        scores = d.predict(features)
        assert len(scores) == 1

    def test_all_anomalous(self) -> None:
        # 用极低阈值模拟"全部标记为异常"
        d = StatisticalDetector(ConfidenceThresholds(high=0.01, low=0.0))
        features = ({"a": 1.0}, {"a": 2.0})
        scores = d.predict(features)
        # 阈值 0.01 意味着大多数分数都会被标记为异常
        assert len(scores) == 2

    def test_all_normal(self) -> None:
        d = StatisticalDetector(ConfidenceThresholds(high=1.0, low=0.0))
        features = ({"a": 1.0}, {"a": 2.0})
        scores = d.predict(features)
        # 阈值 1.0 意味着只有分数=1.0 才会被标记为异常
        for s in scores:
            assert s.is_anomalous is False