"""三态融合 + 判据/贡献度适配器（F-DIAG-01/02/03、C-AI-09/10/11）。

三态输出：明确判定 / 不确定 / 数据不足（C-AI-09）。
结论含判据与贡献度（C-AI-10/11）。
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


from nom.domain.config_schema import ConfidenceThresholds
from nom.domain.fault import FaultModeCatalog, Severity
from nom.ports.anomaly_detector import AnomalyResult, AnomalyScore

__all__ = [
    "DiagnosisStatus",
    "Evidence",
    "RuleHitEvidence",
    "FusionResult",
    "fuse_detections",

]


# ---------------------------------------------------------------------------
# 枚举：三态
# ---------------------------------------------------------------------------

class DiagnosisStatus(StrEnum):
    """诊断状态三态（C-AI-09）。"""

    CONFIRMED = "confirmed"
    UNCERTAIN = "uncertain"
    INSUFFICIENT = "insufficient"


# ---------------------------------------------------------------------------
# 值对象：证据
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Evidence:
    """诊断证据（不可变）。"""

    source: str
    metric: str
    value: float
    contribution: float  # [0, 1]
    description: str

    def __post_init__(self) -> None:
        if not (0.0 <= self.contribution <= 1.0):
            raise ValueError("contribution 必须在 [0, 1] 范围内")


@dataclass(frozen=True, slots=True)
class RuleHitEvidence:
    """规则命中证据（不可变）。"""

    rule_id: str
    rule_version: str
    fault_hint: str
    severity: Severity
    value: float
    threshold: float


# ---------------------------------------------------------------------------
# 值对象：融合结果
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class FusionResult:
    """融合结果（不可变，与 §4.2 ``diagnosis`` 表对应）。"""

    equipment_id: str
    observed_at: datetime
    status: DiagnosisStatus
    anomaly_score: float
    fault_mode_code: str | None
    fault_probs: dict[str, float] | None
    health_score: float | None
    evidence: tuple[Evidence, ...]
    rule_hits: tuple[RuleHitEvidence, ...]
    model_version: str
    feature_version: str
    rule_version: str | None
    data_source: str
    confidence: float

    def is_confirmed(self) -> bool:
        return self.status == DiagnosisStatus.CONFIRMED

    def is_uncertain(self) -> bool:
        return self.status == DiagnosisStatus.UNCERTAIN

    def is_insufficient(self) -> bool:
        return self.status == DiagnosisStatus.INSUFFICIENT

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "equipment_id": self.equipment_id,
            "observed_at": self.observed_at.isoformat(),
            "status": self.status.value,
            "anomaly_score": self.anomaly_score,
            "fault_mode_code": self.fault_mode_code,
            "fault_probs": self.fault_probs,
            "health_score": self.health_score,
            "evidence": [
                {
                    "source": e.source,
                    "metric": e.metric,
                    "value": e.value,
                    "contribution": e.contribution,
                    "description": e.description,
                }
                for e in self.evidence
            ],
            "rule_hits": [
                {
                    "rule_id": r.rule_id,
                    "rule_version": r.rule_version,
                    "fault_hint": r.fault_hint,
                    "severity": r.severity.value,
                    "value": r.value,
                    "threshold": r.threshold,
                }
                for r in self.rule_hits
            ],
            "model_version": self.model_version,
            "feature_version": self.feature_version,
            "rule_version": self.rule_version,
            "data_source": self.data_source,
            "confidence": self.confidence,
        }


# ---------------------------------------------------------------------------
# 融合函数
# ---------------------------------------------------------------------------


def fuse_detections(
    detection_results: tuple[AnomalyResult, ...],
    fault_catalog: FaultModeCatalog,
    thresholds: ConfidenceThresholds,
    data_quality_bad: bool = False,
) -> FusionResult:
    """三态融合。

    - data_quality_bad：返回 INSUFFICIENT（AC-DIAG-02）
    - 所有分数 < thresholds.low：CONFIRMED（正常）
    - 所有分数 ≥ thresholds.high 且一致：CONFIRMED（异常）
    - 分数不一致或介于 low/high 之间：UNCERTAIN
    - evidence 取贡献度最高的 3 个
    - fault_probs 用 softmax 归一化
    - confidence = 1 - 方差（检测器分数一致性）
    """
    if not detection_results:
        return FusionResult(
            equipment_id="unknown",
            observed_at=datetime.now(),
            status=DiagnosisStatus.INSUFFICIENT,
            anomaly_score=0.0,
            fault_mode_code=None,
            fault_probs=None,
            health_score=None,
            evidence=(),
            rule_hits=(),
            model_version="1.0.0",
            feature_version="1.0.0",
            rule_version=None,
            data_source="unknown",
            confidence=0.0,
        )

    # 收集所有分数
    all_scores: list[AnomalyScore] = []
    for r in detection_results:
        all_scores.extend(r.scores)

    if not all_scores:
        return FusionResult(
            equipment_id=detection_results[0].equipment_id,
            observed_at=detection_results[0].observed_at,
            status=DiagnosisStatus.INSUFFICIENT,
            anomaly_score=0.0,
            fault_mode_code=None,
            fault_probs=None,
            health_score=None,
            evidence=(),
            rule_hits=(),
            model_version="1.0.0",
            feature_version="1.0.0",
            rule_version=None,
            data_source=detection_results[0].detector_kind,
            confidence=0.0,
        )

    # 数据质量差 → INSUFFICIENT（AC-DIAG-02）
    if data_quality_bad:
        return FusionResult(
            equipment_id=detection_results[0].equipment_id,
            observed_at=detection_results[0].observed_at,
            status=DiagnosisStatus.INSUFFICIENT,
            anomaly_score=0.0,
            fault_mode_code=None,
            fault_probs=None,
            health_score=None,
            evidence=(),
            rule_hits=(),
            model_version="1.0.0",
            feature_version="1.0.0",
            rule_version=None,
            data_source=detection_results[0].detector_kind,
            confidence=0.0,
        )

    # 计算平均分数与方差
    score_values = [s.value for s in all_scores]
    mean_score = sum(score_values) / len(score_values)
    variance = sum((s - mean_score) ** 2 for s in score_values) / len(score_values)
    confidence = max(0.0, 1.0 - variance)

    # 判断三态
    max_score = max(score_values)
    min_score = min(score_values)

    if max_score < thresholds.low:
        # 所有分数低于低阈值 → CONFIRMED（正常）
        status = DiagnosisStatus.CONFIRMED
        fault_code = None
        fault_probs = None
        health_score = 100.0
    elif min_score >= thresholds.high and variance < 0.01:
        # 所有分数 ≥ 高阈值且一致 → CONFIRMED（异常）
        status = DiagnosisStatus.CONFIRMED
        # 取最高分的测点对应的 fault_mode_code
        max_s = max(all_scores, key=lambda s: s.value)
        fault_code = max_s.sensor_id
        # softmax 归一化
        exp_scores = [math.exp(v * 10) for v in score_values]
        exp_sum = sum(exp_scores)
        if exp_sum > 0:
            fault_probs = {f"mode_{i}": e / exp_sum for i, e in enumerate(exp_scores)}
        else:
            fault_probs = None
        health_score = max(0.0, 100.0 - mean_score * 100)
    else:
        # 分数不一致或介于 low/high 之间 → UNCERTAIN
        status = DiagnosisStatus.UNCERTAIN
        fault_code = None
        fault_probs = None
        health_score = 50.0

    # 生成 evidence（取贡献度最高的 3 个）
    sorted_scores = sorted(all_scores, key=lambda s: s.value, reverse=True)
    evidence_list: list[Evidence] = []
    for i, s in enumerate(sorted_scores[:3]):
        contribution = s.value / max_score if max_score > 0 else 0.0
        evidence_list.append(
            Evidence(
                source=detection_results[0].detector_kind,
                metric=s.sensor_id,
                value=s.value,
                contribution=contribution,
                description=f"测点 {s.sensor_id} 异常分数 {s.value:.4f}",
            )
        )

    return FusionResult(
        equipment_id=detection_results[0].equipment_id,
        observed_at=detection_results[0].observed_at,
        status=status,
        anomaly_score=mean_score,
        fault_mode_code=fault_code,
        fault_probs=fault_probs,
        health_score=health_score,
        evidence=tuple(evidence_list),
        rule_hits=(),
        model_version=detection_results[0].detector_version,
        feature_version="1.0.0",
        rule_version=None,
        data_source=detection_results[0].detector_kind,
        confidence=confidence,
    )
