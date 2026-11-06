"""检测报告与评估报告适配器（F-DET-01、C-AI-07/08）。

定义 ``DetectionReport`` / ``EvaluationReport`` 值对象与 ``evaluate_detector`` 函数。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from nom.domain.golden import compute_confidence_interval
from nom.ports.anomaly_detector import (
    AnomalyDetector,
    AnomalyResult,
    AnomalyScore,
    DetectionError,
)

__all__ = [
    "DetectionReport",
    "EvaluationReport",
    "evaluate_detector",
]


# ---------------------------------------------------------------------------
# 值对象：检测报告
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DetectionReport:
    """检测报告（不可变）。"""

    equipment_id: str
    observed_at: datetime
    detector_kind: str
    detector_version: str
    results: tuple[AnomalyResult, ...]
    anomaly_rate: float
    generated_at: datetime

    def anomalous_sensors(self) -> tuple[str, ...]:
        """返回所有异常测点 ID。"""
        sensors: list[str] = []
        for r in self.results:
            for s in r.scores:
                if s.is_anomalous:
                    sensors.append(s.sensor_id)
        return tuple(sorted(set(sensors)))

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "equipment_id": self.equipment_id,
            "observed_at": self.observed_at.isoformat(),
            "detector_kind": self.detector_kind,
            "detector_version": self.detector_version,
            "anomaly_count": sum(r.anomaly_count for r in self.results),
            "total_count": sum(r.total_count for r in self.results),
            "anomaly_rate": self.anomaly_rate,
        }


# ---------------------------------------------------------------------------
# 值对象：评估报告
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    """评估报告（不可变，C-AI-07/08）。"""

    detector_kind: str
    detector_version: str
    precision: float
    recall: float
    f1: float
    auc_roc: float
    lead_time_hours: float | None
    rul_mae: float | None
    total_samples: int
    anomaly_samples: int
    generated_at: datetime

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "detector_kind": self.detector_kind,
            "detector_version": self.detector_version,
            "precision": self.precision,
            "recall": self.recall,
            "f1": self.f1,
            "auc_roc": self.auc_roc,
            "lead_time_hours": self.lead_time_hours,
            "rul_mae": self.rul_mae,
            "total_samples": self.total_samples,
            "anomaly_samples": self.anomaly_samples,
        }


# ---------------------------------------------------------------------------
# 评估函数
# ---------------------------------------------------------------------------


def evaluate_detector(
    detector: AnomalyDetector,
    features: tuple[dict[str, float], ...],
    labels: tuple[bool, ...],
    lead_times: tuple[float | None, ...] | None = None,
    rul_errors: tuple[float | None, ...] | None = None,
) -> EvaluationReport:
    """用黄金数据集评估检测器。

    Args:
        detector: 待评估的检测器
        features: 特征向量元组
        labels: 标签元组（True = 异常）
        lead_times: 提前预警时间（小时）
        rul_errors: RUL 预测误差

    Returns:
        EvaluationReport
    """
    if not features or not labels:
        return EvaluationReport(
            detector_kind=detector.kind,
            detector_version=detector.version,
            precision=0.0,
            recall=0.0,
            f1=0.0,
            auc_roc=0.0,
            lead_time_hours=None,
            rul_mae=None,
            total_samples=0,
            anomaly_samples=0,
            generated_at=datetime.now(),
        )

    scores = detector.predict(features)
    if not scores:
        return EvaluationReport(
            detector_kind=detector.kind,
            detector_version=detector.version,
            precision=0.0,
            recall=0.0,
            f1=0.0,
            auc_roc=0.0,
            lead_time_hours=None,
            rul_mae=None,
            total_samples=len(features),
            anomaly_samples=sum(labels),
            generated_at=datetime.now(),
        )

    # 计算 precision/recall/f1
    tp = sum(1 for s, lbl in zip(scores, labels) if s.is_anomalous and lbl)
    fp = sum(1 for s, lbl in zip(scores, labels) if s.is_anomalous and not lbl)
    fn = sum(1 for s, lbl in zip(scores, labels) if not s.is_anomalous and lbl)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    # 计算 AUC-ROC
    sorted_pairs = sorted(zip(scores, labels), key=lambda x: x[0].value, reverse=True)
    n_pos = sum(labels)
    n_neg = len(labels) - n_pos
    if n_pos == 0 or n_neg == 0:
        auc_roc = 0.5
    else:
        rank_sum = sum(rank + 1 for rank, (s, lbl) in enumerate(sorted_pairs) if lbl)
        auc_roc = (rank_sum - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)

    # 计算平均 Lead Time
    lead_time_avg: float | None = None
    if lead_times:
        valid_times = [t for t in lead_times if t is not None]
        if valid_times:
            lead_time_avg = sum(valid_times) / len(valid_times)

    # 计算 RUL MAE
    rul_mae: float | None = None
    if rul_errors:
        valid_errors = [e for e in rul_errors if e is not None]
        if valid_errors:
            rul_mae = sum(abs(e) for e in valid_errors) / len(valid_errors)

    return EvaluationReport(
        detector_kind=detector.kind,
        detector_version=detector.version,
        precision=precision,
        recall=recall,
        f1=f1,
        auc_roc=auc_roc,
        lead_time_hours=lead_time_avg,
        rul_mae=rul_mae,
        total_samples=len(features),
        anomaly_samples=sum(labels),
        generated_at=datetime.now(),
    )