"""统计基线异常检测器适配器（F-DET-01、C-AI-01/02）。

先基线后模型：深度模型上线前须证明优于本统计基线。
"""

from __future__ import annotations

import math

from nom.domain.config_schema import ConfidenceThresholds
from nom.ports.anomaly_detector import (
    AnomalyDetector,
    AnomalyScore,
    DetectorKind,
)

__all__ = ["StatisticalDetector"]


class StatisticalDetector(AnomalyDetector):
    """统计基线异常检测器。

    用 Z-score 与 IQR 双通道检测，最终分数 = max(Z, IQR) 归一化到 [0, 1]。
    无需训练，``is_trained`` 始终为 True。
    """

    __slots__ = ("_thresholds", "_jump_rate_limit", "_seed", "_stats")

    VERSION = "1.0.0"

    def __init__(
        self,
        thresholds: ConfidenceThresholds,
        jump_rate_limit: float = 0.25,
        seed: int = 42,
    ) -> None:
        self._thresholds = thresholds
        self._jump_rate_limit = jump_rate_limit
        self._seed = seed
        self._stats: dict[str, dict[str, float]] = {}

    @property
    def kind(self) -> str:
        return DetectorKind.STATISTICAL

    @property
    def version(self) -> str:
        return self.VERSION

    @property
    def is_trained(self) -> bool:
        return True

    def fit(self, features: tuple[dict[str, float], ...]) -> None:
        """统计基线无需训练（空实现）。"""
        pass

    def predict(self, features: tuple[dict[str, float], ...]) -> tuple[AnomalyScore, ...]:
        """预测异常分数。

        对每个特征向量计算：
        - Z-score = |x - mean| / std
        - IQR = (x - median) / (Q3 - Q1)
        - 最终分数 = max(Z, IQR) 经 sigmoid 归一化到 [0, 1]
        """
        if not features:
            return ()

        # 按特征名分组
        by_feature: dict[str, list[float]] = {}
        for fv in features:
            for name, value in fv.items():
                if math.isnan(value) or math.isinf(value):
                    continue
                by_feature.setdefault(name, []).append(value)

        # 计算每个特征的统计量
        stats: dict[str, dict[str, float]] = {}
        for name, values in by_feature.items():
            if len(values) < 2:
                stats[name] = {
                    "mean": values[0] if values else 0.0,
                    "std": 0.0,
                    "median": values[0] if values else 0.0,
                    "q1": values[0] if values else 0.0,
                    "q3": values[0] if values else 0.0,
                }
                continue
            n = len(values)
            sorted_vals = sorted(values)
            mean = sum(values) / n
            variance = sum((x - mean) ** 2 for x in values) / (n - 1)
            std = math.sqrt(variance)
            median = sorted_vals[n // 2]
            q1 = sorted_vals[n // 4]
            q3 = sorted_vals[3 * n // 4]
            stats[name] = {"mean": mean, "std": std, "median": median, "q1": q1, "q3": q3}

        scores: list[AnomalyScore] = []
        for i, fv in enumerate(features):
            max_score = 0.0
            for name, value in fv.items():
                if math.isnan(value) or math.isinf(value):
                    continue
                if name not in stats:
                    continue
                s = stats[name]
                # Z-score
                z = 0.0
                if s["std"] > 1e-9:
                    z = abs(value - s["mean"]) / s["std"]
                # IQR
                iqr_score = 0.0
                iqr = s["q3"] - s["q1"]
                if iqr > 1e-9:
                    iqr_score = abs(value - s["median"]) / iqr
                # 取最大值
                raw = max(z, iqr_score)
                # sigmoid 归一化到 [0, 1]
                norm = 1.0 / (1.0 + math.exp(-raw))
                max_score = max(max_score, norm)

            is_anomalous = max_score >= self._thresholds.high
            scores.append(
                AnomalyScore(
                    sensor_id=f"vector_{i}",
                    value=max_score,
                    is_anomalous=is_anomalous,
                    threshold=self._thresholds.high,
                )
            )

        return tuple(scores)

    def evaluate(
        self,
        features: tuple[dict[str, float], ...],
        labels: tuple[bool, ...],
    ) -> dict[str, float]:
        """评估检测器性能。"""
        if not features or not labels:
            return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "auc_roc": 0.0}

        scores = self.predict(features)
        if not scores:
            return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "auc_roc": 0.0}

        tp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and lbl)
        fp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and not lbl)
        fn = sum(1 for s, lbl in zip(scores, labels, strict=False) if not s.is_anomalous and lbl)
        sum(1 for s, lbl in zip(scores, labels, strict=False) if not s.is_anomalous and not lbl)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        # 简化 AUC-ROC 计算（按分数排序）
        sorted_pairs = sorted(
            zip(scores, labels, strict=False), key=lambda x: x[0].value, reverse=True
        )
        n_pos = sum(labels)
        n_neg = len(labels) - n_pos
        if n_pos == 0 or n_neg == 0:
            auc_roc = 0.5
        else:
            # 简化：用 Wilcoxon-Mann-Whitney 统计量
            rank_sum = 0.0
            for rank, (_s, lbl) in enumerate(sorted_pairs):
                if lbl:
                    rank_sum += rank + 1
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
