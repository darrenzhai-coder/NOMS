"""集成异常检测器适配器（F-DET-01、C-AI-01/02）。

支持 weighted/majority/max 三种融合策略。
检测器权重可从 F-SYS-01 规则加载。
sklearn 不可用时，IsolationForest/GBDT 子检测器 is_trained=False，
ensemble 降级为统计基线。
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass

from nom.ports.anomaly_detector import (
    AnomalyDetector,
    AnomalyScore,
    DetectionError,
    DetectorKind,
)

__all__ = ["EnsembleDetector", "DetectorWeights", "FusionStrategy"]


@dataclass(frozen=True, slots=True)
class DetectorWeights:
    """检测器权重配置。

    权重之和必须等于 1.0（允许 ±0.001 浮点误差）。
    """

    statistical: float = 0.4
    frequency: float = 0.3
    deep_learning: float = 0.3

    def __post_init__(self) -> None:
        errors: list[str] = []
        total = self.statistical + self.frequency + self.deep_learning
        if abs(total - 1.0) > 0.001:
            errors.append(f"权重之和({total:.6f}) 必须 = 1.0")
        if self.statistical < 0 or self.frequency < 0 or self.deep_learning < 0:
            errors.append("权重必须 ≥ 0")
        if errors:
            raise ValueError(f"DetectorWeights 校验失败: {'; '.join(errors)}")

    def to_tuple(self) -> tuple[float, ...]:
        """转换为元组。"""
        return (self.statistical, self.frequency, self.deep_learning)


class FusionStrategy:
    """融合策略枚举。"""

    WEIGHTED = "weighted"
    MAJORITY = "majority"
    MAX = "max"
    MIN = "min"
    MEDIAN = "median"

    @classmethod
    def all(cls) -> tuple[str, ...]:
        """返回所有支持的策略。"""
        return (cls.WEIGHTED, cls.MAJORITY, cls.MAX, cls.MIN, cls.MEDIAN)


class EnsembleDetector(AnomalyDetector):
    """集成异常检测器。

    融合策略：
    - weighted: 加权平均（默认）
    - majority: 多数投票
    - max: 取最大分数
    - min: 取最小分数
    - median: 取中位数
    """

    __slots__ = ("_detectors", "_weights", "_fusion", "_detector_kinds")

    VERSION = "1.0.0"

    def __init__(
        self,
        detectors: tuple[AnomalyDetector, ...],
        weights: tuple[float, ...] | None = None,
        fusion: str = "weighted",
    ) -> None:
        if not detectors:
            raise ValueError("detectors 不能为空")
        if fusion not in FusionStrategy.all():
            raise ValueError(f"不支持的融合策略: {fusion}，支持: {FusionStrategy.all()}")
        self._detectors = detectors
        self._weights = weights
        self._fusion = fusion
        self._detector_kinds = tuple(d.kind for d in detectors)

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

    def predict(self, features: tuple[dict[str, float], ...]) -> tuple[AnomalyScore, ...]:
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
            values = [scores[i].value for scores in all_scores if i < len(scores)]
            if not values:
                score_val = 0.0
            elif self._fusion == "weighted":
                weighted_sum = 0.0
                for j, scores in enumerate(all_scores):
                    if i < len(scores):
                        weighted_sum += scores[i].value * weights[j]
                score_val = weighted_sum
            elif self._fusion == "majority":
                votes = sum(
                    1 for scores in all_scores if i < len(scores) and scores[i].is_anomalous
                )
                score_val = 1.0 if votes > n_detectors / 2 else 0.0
            elif self._fusion == "max":
                score_val = max(values)
            elif self._fusion == "min":
                score_val = min(values)
            elif self._fusion == "median":
                sorted_vals = sorted(values)
                mid = len(sorted_vals) // 2
                score_val = (
                    sorted_vals[mid]
                    if len(sorted_vals) % 2 == 1
                    else (sorted_vals[mid - 1] + sorted_vals[mid]) / 2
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

        tp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and lbl)
        fp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and not lbl)
        fn = sum(1 for s, lbl in zip(scores, labels, strict=False) if not s.is_anomalous and lbl)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        # 简化 AUC-ROC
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
        for detector in self._detectors:
            with contextlib.suppress(Exception):
                detector.close()
