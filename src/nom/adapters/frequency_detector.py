"""频域异常检测器适配器（F-DET-01、C-AI-01/02）。

基于 FFT、频谱分析、包络分析、倒谱分析检测异常。
纯 Python 实现，无需外部依赖。
"""

from __future__ import annotations

from dataclasses import dataclass

from nom.adapters.feature_computer_freq import (
    FrequencyDomainFeatures,
    compute_frequency_features,
)
from nom.domain.config_schema import ConfidenceThresholds
from nom.ports.anomaly_detector import (
    AnomalyDetector,
    AnomalyScore,
    DetectorKind,
)

__all__ = ["FrequencyDetector"]


@dataclass(frozen=True, slots=True)
class _FrequencyThresholds:
    """频域异常阈值。"""

    peak_amplitude: float = 0.5
    spectral_centroid: float = 0.3
    spectral_bandwidth: float = 0.3
    harmonic_ratio: float = 0.3
    envelope_peak: float = 0.5
    cepstrum_peak: float = 0.3


class FrequencyDetector(AnomalyDetector):
    """频域异常检测器。

    基于频域特征（频谱、包络、倒谱）检测异常。
    每个特征维度独立计算异常分数，最终取最大值。
    """

    __slots__ = ("_thresholds", "_freq_thresholds", "_sampling_rate", "_stats")

    VERSION = "1.0.0"

    def __init__(
        self,
        thresholds: ConfidenceThresholds,
        freq_thresholds: _FrequencyThresholds | None = None,
        sampling_rate: float = 1000.0,
    ) -> None:
        self._thresholds = thresholds
        self._freq_thresholds = freq_thresholds or _FrequencyThresholds()
        self._sampling_rate = sampling_rate
        self._stats: dict[str, dict[str, float]] = {}

    @property
    def kind(self) -> str:
        return DetectorKind.ISOLATION_FOREST  # 复用类型标识

    @property
    def version(self) -> str:
        return self.VERSION

    @property
    def is_trained(self) -> bool:
        return True

    def fit(self, features: tuple[dict[str, float], ...]) -> None:
        """频域检测器无需训练（空实现）。"""
        pass

    def predict(self, features: tuple[dict[str, float], ...]) -> tuple[AnomalyScore, ...]:
        """预测异常分数。

        对每个特征向量：
        1. 提取频域特征
        2. 计算各维度异常分数
        3. 取最大值作为最终分数
        """
        if not features:
            return ()

        scores: list[AnomalyScore] = []
        for i, fv in enumerate(features):
            # 提取信号数据
            signal = self._extract_signal(fv)
            if not signal:
                scores.append(
                    AnomalyScore(
                        sensor_id=f"vector_{i}",
                        value=0.0,
                        is_anomalous=False,
                        threshold=self._thresholds.high,
                    )
                )
                continue

            # 计算频域特征
            freq_features = compute_frequency_features(signal, self._sampling_rate)

            # 计算各维度异常分数
            score = self._compute_anomaly_score(freq_features)

            is_anomalous = score >= self._thresholds.high
            scores.append(
                AnomalyScore(
                    sensor_id=f"vector_{i}",
                    value=score,
                    is_anomalous=is_anomalous,
                    threshold=self._thresholds.high,
                )
            )

        return tuple(scores)

    def _extract_signal(self, features: dict[str, float]) -> list[float]:
        """从特征字典中提取信号数据。"""
        # 假设特征字典包含时序数据键
        signal_keys = [k for k in features if k.startswith("signal_")]
        if signal_keys:
            return [features[k] for k in sorted(signal_keys)]

        # 如果没有信号键，使用所有数值特征
        values = [v for v in features.values() if isinstance(v, (int, float))]
        return values if values else []

    def _compute_anomaly_score(self, freq_features: FrequencyDomainFeatures) -> float:
        """计算频域异常分数。"""
        spectrum = freq_features.spectrum
        envelope = freq_features.envelope
        cepstrum = freq_features.cepstrum

        # 频谱异常分数
        spectrum_score = 0.0
        if spectrum.peak_amplitude > self._freq_thresholds.peak_amplitude:
            spectrum_score = min(1.0, spectrum.peak_amplitude)

        # 频谱质心异常
        centroid_score = 0.0
        if spectrum.spectral_centroid > self._freq_thresholds.spectral_centroid:
            centroid_score = min(1.0, spectrum.spectral_centroid / 1000.0)

        # 带宽异常
        bandwidth_score = 0.0
        if spectrum.spectral_bandwidth > self._freq_thresholds.spectral_bandwidth:
            bandwidth_score = min(1.0, spectrum.spectral_bandwidth / 1000.0)

        # 谐波比异常（低谐波比表示异常）
        harmonic_score = 0.0
        if spectrum.harmonic_ratio < self._freq_thresholds.harmonic_ratio:
            harmonic_score = 1.0 - spectrum.harmonic_ratio

        # 包络异常
        envelope_score = 0.0
        if envelope.envelope_peak > self._freq_thresholds.envelope_peak:
            envelope_score = min(1.0, envelope.envelope_peak)

        # 倒谱异常
        cepstrum_score = 0.0
        if cepstrum.cepstrum_peak > self._freq_thresholds.cepstrum_peak:
            cepstrum_score = min(1.0, cepstrum.cepstrum_peak)

        # 取最大值
        scores = [
            spectrum_score,
            centroid_score,
            bandwidth_score,
            harmonic_score,
            envelope_score,
            cepstrum_score,
        ]
        return max(scores) if scores else 0.0

    def evaluate(
        self,
        features: tuple[dict[str, float], ...],
        labels: tuple[bool, ...],
    ) -> dict[str, float]:
        """评估检测器性能。"""
        if not features or not labels:
            return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "auc_roc": 0.5}

        scores = self.predict(features)
        if not scores:
            return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "auc_roc": 0.5}

        tp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and lbl)
        fp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and not lbl)
        fn = sum(1 for s, lbl in zip(scores, labels, strict=False) if not s.is_anomalous and lbl)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        # AUC-ROC 简化计算
        sorted_pairs = sorted(
            zip(scores, labels, strict=False), key=lambda x: x[0].value, reverse=True
        )
        n_pos = sum(labels)
        n_neg = len(labels) - n_pos
        if n_pos == 0 or n_neg == 0:
            auc_roc = 0.5
        else:
            rank_sum = sum(rank + 1 for rank, (s, lbl) in enumerate(sorted_pairs) if lbl)
            auc_roc = (rank_sum - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)

        return {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "auc_roc": auc_roc,
        }

    def close(self) -> None:
        """释放资源。"""
        pass
