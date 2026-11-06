"""集成异常检测器适配器（F-DET-01）。

支持 weighted/majority/max 三种融合策略。
sklearn 不可用时，IsolationForest/GBDT 子检测器 is_trained=False，
ensemble 降级为统计基线。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from nom.ports.anomaly_detector import (
    AnomalyDetector,
    AnomalyResult,
    AnomalyScore,
    DetectionError,
    DetectorKind,
)

__all__ = ["EnsembleDetector"]


class EnsembleDetector(AnomalyDetector):
    """集成异常检测器。

    融合策略：
    - weighted: 加权平均
    - majority: 多数投票
    - max: 取最大分数
    """

    __slots__ = ("_detectors", "_weights", "_fusion")

    VERSION = "1.0.0"

    def __init__(
        self,
        detectors: tuple[AnomalyDetector, ...],
        weights: tuple[float, ...] | None = None,
        fusion: str = "weighted",
    ) -> None:
        if not detectors:
            raise ValueError("detectors 不能为空")
        self._detectors = detectors
        self._weights = weights
        self._fusion = fusion

    @property
    def kind(self) -> str:
        return DetectorKind.ENSEMBLE

    @property
    def version(self) -> str:
        versions = [d.version for d in self._detectors]
        return f"ensemble_{'+'.join(versions)}"

    @property
    def is_trained(self) -> bool:
        return all(d.is_trained for d in self._detectors)

    def fit(self, features: tuple[dict[str, float], ...]) -> None:
        """依次 fit 每个子检测器。"""
        for detector in self._detectors:
            try:
                detector.fit(features)
            except Exception as exc:
                raise DetectionError(
                    detector=detector.kind,
                    message=f"训练失败: {exc}",
                ) from exc

    def predict(
        self, features: tuple[dict[str, float], ...]
    ) -> tuple[AnomalyScore, ...]:
        """预测异常分数。

        融合策略：
        - weighted: 加权平均
        - majority: 多数投票
        - max: 取最大分数
        """
        if not features:
            return ()

        # 收集所有子检测器的分数
        all_scores: list[tuple[AnomalyScore, ...]] = []
        for detector in self._detectors:
            try:
                scores = detector.predict(features)
                all_scores.append(scores)
            except Exception:
                # 子检测器失败时返回零分数
                zero_scores = tuple(
                    AnomalyScore(
                        sensor_id=f"vector_{i}",
                        value=0.0,
                        is_anomalous=False,
                        threshold=0.5,
                    )
                    for i in range(len(features))
                )
                all_scores.append(zero_scores)

        if not all_scores:
            return ()

        # 融合
        n_features = len(features)
        n_detectors = len(all_scores)
        final_scores: list[AnomalyScore] = []

        # 归一化权重
        weights = self._weights
        if weights is None:
            weights = tuple(1.0 / n_detectors for _ in range(n_detectors))
        else:
            w_sum = sum(weights)
            if w_sum > 0:
                weights = tuple(w / w_sum for w in weights)
            else:
                weights = tuple(1.0 / n_detectors for _ in range(n_detectors))

        for i in range(n_features):
            if self._fusion == "weighted":
                # 加权平均
                weighted_sum = 0.0
                for j, scores in enumerate(all_scores):
                    if i < len(scores):
                        weighted_sum += scores[i].value * weights[j]
                score_val = weighted_sum
            elif self._fusion == "majority":
                # 多数投票
                votes = sum(
                    1 for scores in all_scores
                    if i < len(scores) and scores[i].is_anomalous
                )
                score_val = 1.0 if votes > n_detectors / 2 else 0.0
            elif self._fusion == "max":
                # 取最大分数
                score_val = max(
                    (scores[i].value for scores in all_scores if i < len(scores)),
                    default=0.0,
                )
            else:
                score_val = 0.0

            is_anomalous = score_val >= 0.5
            final_scores.append(
                AnomalyScore(
                    sensor_id=f"vector_{i}",
                    value=score_val,
                    is_anomalous=is_anomalous,
                    threshold=0.5,
                )
            )

        return tuple(final_scores)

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

        tp = sum(1 for s, lbl in zip(scores, labels) if s.is_anomalous and lbl)
        fp = sum(1 for s, lbl in zip(scores, labels) if s.is_anomalous and not lbl)
        fn = sum(1 for s, lbl in zip(scores, labels) if not s.is_anomalous and lbl)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        # 简化 AUC-ROC
        sorted_pairs = sorted(zip(scores, labels), key=lambda x: x[0].value, reverse=True)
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
        for detector in self._detectors:
            try:
                detector.close()
            except Exception:
                pass