"""三态融合值对象（F-DIAG-01/02/03、C-AI-09/10/11）。

从 ``fusion`` 拆出，保证单文件 ≤400 行（C-ARCH-03）。
所有值对象均为不可变 dataclass。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from nom.domain.fault import Severity

__all__ = [
    "DiagnosisStatus",
    "Evidence",
    "RuleHitEvidence",
    "FaultLocation",
    "FaultSeverity",
    "FaultReason",
    "FusionResult",
]


class DiagnosisStatus(StrEnum):
    """诊断状态三态（C-AI-09）。"""

    CONFIRMED = "confirmed"
    UNCERTAIN = "uncertain"
    INSUFFICIENT = "insufficient"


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


@dataclass(frozen=True, slots=True)
class FaultLocation:
    """故障定位（不可变）。"""

    component: str
    subsystem: str
    location: str
    sensor_id: str
    confidence: float = 0.9

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence 必须在 [0, 1] 范围内")


@dataclass(frozen=True, slots=True)
class FaultSeverity:
    """故障严重程度（不可变）。"""

    level: str
    degradation: float
    severity_score: float
    remaining_life_percent: float
    description: str

    def __post_init__(self) -> None:
        if not (0.0 <= self.degradation <= 1.0):
            raise ValueError("degradation 必须在 [0, 1] 范围内")
        if not (0.0 <= self.severity_score <= 100.0):
            raise ValueError("severity_score 必须在 [0, 100] 范围内")


@dataclass(frozen=True, slots=True)
class FaultReason:
    """故障原因（不可变）。"""

    primary_cause: str
    secondary_causes: tuple[str, ...]
    confidence: float
    suggested_actions: tuple[str, ...]
    fault_mode_code: str
    kb_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence 必须在 [0, 1] 范围内")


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
    # F-DIAG-01 增强字段
    fault_location: dict[str, object] | None = None
    fault_severity: dict[str, object] | None = None
    fault_reason: dict[str, object] | None = None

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
            "fault_location": self.fault_location,
            "fault_severity": self.fault_severity,
            "fault_reason": self.fault_reason,
        }
