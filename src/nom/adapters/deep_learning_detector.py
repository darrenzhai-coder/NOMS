"""深度学习异常检测器适配器（F-DET-01、C-AI-01/02）。

基于 AutoEncoder/LSTM 的异常检测。
当前为模拟实现，无真实模型依赖。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from nom.domain.config_schema import ConfidenceThresholds
from nom.ports.anomaly_detector import (
    AnomalyDetector,
    AnomalyScore,
    DetectorKind,
)

__all__ = ["DeepLearningDetector"]


@dataclass(frozen=True, slots=True)
class _DLConfig:
    """深度学习检测器配置。"""

    model_type: str = "autoencoder"
    latent_dim: int = 8
    reconstruction_threshold: float = 0.3
    anomaly_threshold: float = 0.5


class DeepLearningDetector(AnomalyDetector):
    """深度学习异常检测器。

    基于 AutoEncoder/LSTM 的重构误差检测异常。
    当前为模拟实现，无真实模型依赖。
    """

    __slots__ = ("_thresholds", "_config", "_trained", "_reconstruction_error")

    VERSION = "1.0.0"

    def __init__(
        self,
        thresholds: ConfidenceThresholds,
        config: _DLConfig | None = None,
    ) -> None:
        self._thresholds = thresholds
        self._config = config or _DLConfig()
        self._trained = False
        self._reconstruction_error: float = 0.0

    @property
    def kind(self) -> str:
        return DetectorKind.ENSEMBLE  # 复用类型标识

    @property
    def version(self) -> str:
        return self.VERSION

    @property
    def is_trained(self) -> bool:
        return self._trained

    def fit(self, features: tuple[dict[str, float], ...]) -> None:
        """训练深度学习模型。

        当前为模拟实现，计算特征统计量作为"训练"。
        """
        if not features:
            return

        # 计算特征统计量
        by_feature: dict[str, list[float]] = {}
        for fv in features:
            for name, value in fv.items():
                if math.isnan(value) or math.isinf(value):
                    continue
                by_feature.setdefault(name, []).append(value)

        # 计算均值和标准差
        stats: dict[str, dict[str, float]] = {}
        for name, values in by_feature.items():
            if len(values) < 2:
                stats[name] = {"mean": values[0] if values else 0.0, "std": 0.0}
                continue
            mean = sum(values) / len(values)
            variance = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
            stats[name] = {"mean": mean, "std": math.sqrt(variance)}

        # 计算平均重构误差
        errors: list[float] = []
        for fv in features:
            for name, value in fv.items():
                if name in stats:
                    s = stats[name]
                    if s["std"] > 1e-9:
                        error = abs(value - s["mean"]) / s["std"]
                        errors.append(error)

        self._reconstruction_error = sum(errors) / len(errors) if errors else 0.0
        self._trained = True

    def predict(self, features: tuple[dict[str, float], ...]) -> tuple[AnomalyScore, ...]:
        """预测异常分数。

        基于重构误差检测异常。
        """
        if not features:
            return ()

        scores: list[AnomalyScore] = []
        for i, fv in enumerate(features):
            # 计算重构误差
            error = self._compute_reconstruction_error(fv)

            # 归一化到 [0, 1]
            score = min(1.0, error / (self._reconstruction_error + 1e-9))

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

    def _compute_reconstruction_error(self, features: dict[str, float]) -> float:
        """计算重构误差。"""
        if not features:
            return 0.0

        errors: list[float] = []
        for value in features.values():
            if math.isnan(value) or math.isinf(value):
                continue
            # 模拟重构误差：基于特征值的统计特性
            # 实际实现中应使用训练好的模型
            error = abs(value) / (abs(value) + 1.0)
            errors.append(error)

        return sum(errors) / len(errors) if errors else 0.0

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
