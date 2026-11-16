"""多技术融合检测器单元测试（F-DET-01、C-AI-01/02）。

覆盖：StatisticalDetector、FrequencyDetector、DeepLearningDetector、EnsembleDetector。
"""

from __future__ import annotations

import pytest

from nom.adapters.deep_learning_detector import DeepLearningDetector, _DLConfig
from nom.adapters.ensemble_detector import DetectorWeights, EnsembleDetector, FusionStrategy
from nom.adapters.frequency_detector import FrequencyDetector, _FrequencyThresholds
from nom.adapters.statistical_detector import StatisticalDetector
from nom.domain.config_schema import ConfidenceThresholds

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_THRESHOLDS = ConfidenceThresholds(high=0.8, low=0.2)


def _make_features(n: int = 10, anomaly_ratio: float = 0.0) -> tuple[dict[str, float], ...]:
    """生成测试特征。"""
    features = []
    for i in range(n):
        fv = {"vibration_rms": 1.0 + i * 0.1, "temperature": 50.0 + i * 0.5}
        if i < n * anomaly_ratio:
            fv["vibration_rms"] = 10.0 + i * 0.5
            fv["temperature"] = 100.0 + i * 2.0
        features.append(fv)
    return tuple(features)


def _make_labels(n: int = 10, anomaly_ratio: float = 0.0) -> tuple[bool, ...]:
    """生成测试标签。"""
    labels = [False] * n
    for i in range(int(n * anomaly_ratio)):
        labels[i] = True
    return tuple(labels)


# ---------------------------------------------------------------------------
# DetectorWeights
# ---------------------------------------------------------------------------


class TestDetectorWeights:
    def test_default_weights_sum_to_one(self) -> None:
        w = DetectorWeights()
        assert abs(w.statistical + w.frequency + w.deep_learning - 1.0) < 0.001

    def test_custom_weights(self) -> None:
        w = DetectorWeights(statistical=0.5, frequency=0.3, deep_learning=0.2)
        assert w.statistical == 0.5
        assert w.frequency == 0.3
        assert w.deep_learning == 0.2

    def test_invalid_weights_sum(self) -> None:
        with pytest.raises(ValueError, match="权重之和"):
            DetectorWeights(statistical=0.5, frequency=0.5, deep_learning=0.5)

    def test_negative_weights(self) -> None:
        with pytest.raises(ValueError, match="权重必须"):
            DetectorWeights(statistical=-0.1, frequency=0.5, deep_learning=0.6)

    def test_to_tuple(self) -> None:
        w = DetectorWeights()
        t = w.to_tuple()
        assert len(t) == 3
        assert abs(sum(t) - 1.0) < 0.001


# ---------------------------------------------------------------------------
# FusionStrategy
# ---------------------------------------------------------------------------


class TestFusionStrategy:
    def test_all_strategies(self) -> None:
        strategies = FusionStrategy.all()
        assert "weighted" in strategies
        assert "majority" in strategies
        assert "max" in strategies
        assert "min" in strategies
        assert "median" in strategies

    def test_constants(self) -> None:
        assert FusionStrategy.WEIGHTED == "weighted"
        assert FusionStrategy.MAJORITY == "majority"
        assert FusionStrategy.MAX == "max"
        assert FusionStrategy.MIN == "min"
        assert FusionStrategy.MEDIAN == "median"


# ---------------------------------------------------------------------------
# StatisticalDetector
# ---------------------------------------------------------------------------


class TestStatisticalDetector:
    def test_predict_empty_features(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        scores = detector.predict(())
        assert scores == ()

    def test_predict_normal_features(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.0)
        scores = detector.predict(features)
        assert len(scores) == 10
        for s in scores:
            assert 0.0 <= s.value <= 1.0

    def test_predict_anomalous_features(self) -> None:
        thresholds = ConfidenceThresholds(high=0.5, low=0.1)
        detector = StatisticalDetector(thresholds)
        features = _make_features(10, anomaly_ratio=0.5)
        scores = detector.predict(features)
        assert len(scores) == 10
        anomalous_count = sum(1 for s in scores if s.is_anomalous)
        assert anomalous_count > 0

    def test_evaluate(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.3)
        labels = _make_labels(10, anomaly_ratio=0.3)
        metrics = detector.evaluate(features, labels)
        assert "precision" in metrics
        assert "recall" in metrics
        assert "f1" in metrics
        assert "auc_roc" in metrics
        assert 0.0 <= metrics["precision"] <= 1.0
        assert 0.0 <= metrics["recall"] <= 1.0
        assert 0.0 <= metrics["f1"] <= 1.0

    def test_is_trained(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        assert detector.is_trained is True

    def test_kind(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        assert detector.kind == "statistical"


# ---------------------------------------------------------------------------
# FrequencyDetector
# ---------------------------------------------------------------------------


class TestFrequencyDetector:
    def test_predict_empty_features(self) -> None:
        detector = FrequencyDetector(_THRESHOLDS)
        scores = detector.predict(())
        assert scores == ()

    def test_predict_with_features(self) -> None:
        detector = FrequencyDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.0)
        scores = detector.predict(features)
        assert len(scores) == 10
        for s in scores:
            assert 0.0 <= s.value <= 1.0

    def test_predict_with_signal_keys(self) -> None:
        detector = FrequencyDetector(_THRESHOLDS)
        features = ({"signal_0": 1.0, "signal_1": 2.0, "signal_2": 1.5},)
        scores = detector.predict(features)
        assert len(scores) == 1

    def test_evaluate(self) -> None:
        detector = FrequencyDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.3)
        labels = _make_labels(10, anomaly_ratio=0.3)
        metrics = detector.evaluate(features, labels)
        assert "precision" in metrics
        assert "recall" in metrics
        assert "f1" in metrics
        assert "auc_roc" in metrics

    def test_is_trained(self) -> None:
        detector = FrequencyDetector(_THRESHOLDS)
        assert detector.is_trained is True

    def test_kind(self) -> None:
        detector = FrequencyDetector(_THRESHOLDS)
        assert detector.kind == "isolation_forest"

    def test_custom_freq_thresholds(self) -> None:
        freq_thresholds = _FrequencyThresholds(peak_amplitude=0.3)
        detector = FrequencyDetector(_THRESHOLDS, freq_thresholds=freq_thresholds)
        assert detector._freq_thresholds.peak_amplitude == 0.3


# ---------------------------------------------------------------------------
# DeepLearningDetector
# ---------------------------------------------------------------------------


class TestDeepLearningDetector:
    def test_predict_empty_features(self) -> None:
        detector = DeepLearningDetector(_THRESHOLDS)
        scores = detector.predict(())
        assert scores == ()

    def test_predict_before_fit(self) -> None:
        detector = DeepLearningDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.0)
        scores = detector.predict(features)
        assert len(scores) == 10
        for s in scores:
            assert 0.0 <= s.value <= 1.0

    def test_fit_and_predict(self) -> None:
        detector = DeepLearningDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.0)
        detector.fit(features)
        assert detector.is_trained is True
        scores = detector.predict(features)
        assert len(scores) == 10

    def test_evaluate(self) -> None:
        detector = DeepLearningDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.3)
        labels = _make_labels(10, anomaly_ratio=0.3)
        detector.fit(features)
        metrics = detector.evaluate(features, labels)
        assert "precision" in metrics
        assert "recall" in metrics
        assert "f1" in metrics
        assert "auc_roc" in metrics

    def test_custom_config(self) -> None:
        config = _DLConfig(model_type="lstm", latent_dim=16)
        detector = DeepLearningDetector(_THRESHOLDS, config=config)
        assert detector._config.model_type == "lstm"
        assert detector._config.latent_dim == 16

    def test_kind(self) -> None:
        detector = DeepLearningDetector(_THRESHOLDS)
        assert detector.kind == "ensemble"


# ---------------------------------------------------------------------------
# EnsembleDetector
# ---------------------------------------------------------------------------


class TestEnsembleDetector:
    def _make_detectors(self) -> tuple[StatisticalDetector, FrequencyDetector]:
        return (
            StatisticalDetector(_THRESHOLDS),
            FrequencyDetector(_THRESHOLDS),
        )

    def test_empty_detectors(self) -> None:
        with pytest.raises(ValueError, match="detectors 不能为空"):
            EnsembleDetector(())

    def test_invalid_fusion_strategy(self) -> None:
        detectors = self._make_detectors()
        with pytest.raises(ValueError, match="不支持的融合策略"):
            EnsembleDetector(detectors, fusion="invalid")

    def test_weighted_fusion(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors, fusion="weighted")
        features = _make_features(10, anomaly_ratio=0.3)
        scores = ensemble.predict(features)
        assert len(scores) == 10

    def test_majority_fusion(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors, fusion="majority")
        features = _make_features(10, anomaly_ratio=0.3)
        scores = ensemble.predict(features)
        assert len(scores) == 10

    def test_max_fusion(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors, fusion="max")
        features = _make_features(10, anomaly_ratio=0.3)
        scores = ensemble.predict(features)
        assert len(scores) == 10

    def test_min_fusion(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors, fusion="min")
        features = _make_features(10, anomaly_ratio=0.3)
        scores = ensemble.predict(features)
        assert len(scores) == 10

    def test_median_fusion(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors, fusion="median")
        features = _make_features(10, anomaly_ratio=0.3)
        scores = ensemble.predict(features)
        assert len(scores) == 10

    def test_with_custom_weights(self) -> None:
        detectors = self._make_detectors()
        weights = (0.7, 0.3)
        ensemble = EnsembleDetector(detectors, weights=weights, fusion="weighted")
        features = _make_features(10, anomaly_ratio=0.3)
        scores = ensemble.predict(features)
        assert len(scores) == 10

    def test_evaluate(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors, fusion="weighted")
        features = _make_features(10, anomaly_ratio=0.3)
        labels = _make_labels(10, anomaly_ratio=0.3)
        metrics = ensemble.evaluate(features, labels)
        assert "precision" in metrics
        assert "recall" in metrics
        assert "f1" in metrics
        assert "auc_roc" in metrics

    def test_is_trained(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors)
        assert ensemble.is_trained is True

    def test_kind(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors)
        assert ensemble.kind == "ensemble"

    def test_version(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors)
        assert "ensemble_" in ensemble.version

    def test_fit_propagates_to_detectors(self) -> None:
        detectors = (DeepLearningDetector(_THRESHOLDS),)
        ensemble = EnsembleDetector(detectors)
        features = _make_features(10, anomaly_ratio=0.0)
        ensemble.fit(features)
        assert detectors[0].is_trained is True

    def test_close_propagates_to_detectors(self) -> None:
        detectors = self._make_detectors()
        ensemble = EnsembleDetector(detectors)
        ensemble.close()
        assert True  # 不应抛异常


# ---------------------------------------------------------------------------
# 边界值测试
# ---------------------------------------------------------------------------


class TestDetectorEdgeCases:
    def test_nan_values(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        features = ({"vibration": float("nan")},)
        scores = detector.predict(features)
        assert len(scores) == 1
        assert scores[0].value == 0.0

    def test_inf_values(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        features = ({"vibration": float("inf")},)
        scores = detector.predict(features)
        assert len(scores) == 1
        assert scores[0].value == 0.0

    def test_single_feature(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        features = ({"vibration": 1.0},)
        scores = detector.predict(features)
        assert len(scores) == 1

    def test_empty_labels(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.0)
        metrics = detector.evaluate(features, ())
        assert metrics["precision"] == 0.0
        assert metrics["recall"] == 0.0
        assert metrics["f1"] == 0.0

    def test_all_anomalous_labels(self) -> None:
        detector = StatisticalDetector(_THRESHOLDS)
        features = _make_features(10, anomaly_ratio=0.0)
        labels = (True,) * 10
        metrics = detector.evaluate(features, labels)
        assert "auc_roc" in metrics
