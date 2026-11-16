"""三态融合 + 判据/贡献度适配器（F-DIAG-01/02/03、C-AI-09/10/11）。

三态输出：明确判定 / 不确定 / 数据不足（C-AI-09）。
结论含判据与贡献度（C-AI-10/11）。

增强功能（F-DIAG-01）：
- 故障定位：基于 sensor_id 映射到设备部件
- 故障程度量化：基于健康分退化程度
- 故障原因推理：基于规则引擎 + 历史模式
"""

from __future__ import annotations

import math

from nom.adapters.clock_system import SystemClock
from nom.adapters.fusion_support import (
    _SENSOR_MAPPING_CACHE as _SENSOR_MAPPING_CACHE,
)
from nom.adapters.fusion_support import (
    SensorMapping as SensorMapping,
)
from nom.adapters.fusion_support import (
    create_enhancer,
    infer_reason,
    load_sensor_mapping,
    locate_fault,
    quantify_severity,
)
from nom.adapters.fusion_types import (
    DiagnosisStatus,
    Evidence,
    FaultLocation,
    FaultReason,
    FaultSeverity,
    FusionResult,
    RuleHitEvidence,
)
from nom.domain.config_schema import ConfidenceThresholds
from nom.domain.fault import FaultModeCatalog
from nom.ports.anomaly_detector import AnomalyResult, AnomalyScore
from nom.ports.clock import Clock

__all__ = [
    "DiagnosisStatus",
    "Evidence",
    "RuleHitEvidence",
    "FaultLocation",
    "FaultSeverity",
    "FaultReason",
    "FusionResult",
    "fuse_detections",
    "load_sensor_mapping",
    "create_enhancer",
]


def fuse_detections(
    detection_results: tuple[AnomalyResult, ...],
    fault_catalog: FaultModeCatalog,
    thresholds: ConfidenceThresholds,
    data_quality_bad: bool = False,
    clock: Clock | None = None,
) -> FusionResult:
    """三态融合。

    - data_quality_bad：返回 INSUFFICIENT（AC-DIAG-02）
    - 所有分数 < thresholds.low：CONFIRMED（正常）
    - 所有分数 ≥ thresholds.high 且一致：CONFIRMED（异常）
    - 分数不一致或介于 low/high 之间：UNCERTAIN
    - evidence 取贡献度最高的 3 个
    - fault_probs 用 softmax 归一化
    - confidence = 1 - 方差（检测器分数一致性）

    Args:
        clock: 时间来源；未注入时使用系统时钟（C-ARCH-04）。
    """
    if not detection_results:
        return FusionResult(
            equipment_id="unknown",
            observed_at=(clock or SystemClock()).now_utc(),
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
    for s in sorted_scores[:3]:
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

    # F-DIAG-01 增强：故障定位、程度量化、原因推理
    fault_location: dict[str, object] | None = None
    fault_severity: dict[str, object] | None = None
    fault_reason: dict[str, object] | None = None

    if status == DiagnosisStatus.CONFIRMED and fault_code is not None:
        # 故障定位
        location = locate_fault(fault_code)
        if location is not None:
            fault_location = {
                "component": location.component,
                "subsystem": location.subsystem,
                "location": location.location,
                "sensor_id": location.sensor_id,
                "confidence": location.confidence,
            }

        # 故障程度量化
        severity = quantify_severity(health_score, mean_score)
        fault_severity = {
            "level": severity.level,
            "degradation": severity.degradation,
            "severity_score": severity.severity_score,
            "remaining_life_percent": severity.remaining_life_percent,
            "description": severity.description,
        }

        # 故障原因推理
        reason = infer_reason(
            fault_catalog, fault_code, tuple(s.sensor_id for s in sorted_scores[:3])
        )
        if reason is not None:
            fault_reason = {
                "primary_cause": reason.primary_cause,
                "secondary_causes": reason.secondary_causes,
                "confidence": reason.confidence,
                "suggested_actions": reason.suggested_actions,
                "fault_mode_code": reason.fault_mode_code,
                "kb_refs": reason.kb_refs,
            }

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
        fault_location=fault_location,
        fault_severity=fault_severity,
        fault_reason=fault_reason,
    )
