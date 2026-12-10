"""检测器评估指标公共实现（F-DET-01）。

四个检测器（统计/频域/深度学习/集成）共用同一套 precision/recall/F1/AUC 计算，
避免重复实现导致口径漂移。空输入的 AUC 基准由调用方指定，保持既有行为。
"""

from __future__ import annotations

from collections.abc import Sequence

from nom.ports.anomaly_detector import AnomalyScore

__all__ = ["evaluate_scores"]


def evaluate_scores(
    scores: Sequence[AnomalyScore],
    labels: Sequence[bool],
    *,
    empty_auc: float,
) -> dict[str, float]:
    """按检测结果与标签计算评估指标。

    Args:
        scores: 检测器输出分数。
        labels: 真实标签（与 ``scores`` 按位置对齐，长度不一致时按 ``zip`` 截断）。
        empty_auc: 空输入时的 AUC 基准值（各检测器历史口径不同，由调用方传入）。

    Returns:
        含 ``precision`` / ``recall`` / ``f1`` / ``auc_roc`` 的字典。
    """
    if not scores or not labels:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "auc_roc": empty_auc}

    tp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and lbl)
    fp = sum(1 for s, lbl in zip(scores, labels, strict=False) if s.is_anomalous and not lbl)
    fn = sum(1 for s, lbl in zip(scores, labels, strict=False) if not s.is_anomalous and lbl)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    sorted_pairs = sorted(zip(scores, labels, strict=False), key=lambda x: x[0].value, reverse=True)
    n_pos = sum(labels)
    n_neg = len(labels) - n_pos
    if n_pos == 0 or n_neg == 0:
        auc_roc = 0.5
    else:
        rank_sum = sum(rank + 1 for rank, (_s, lbl) in enumerate(sorted_pairs) if lbl)
        auc_roc = (rank_sum - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "auc_roc": auc_roc,
    }
