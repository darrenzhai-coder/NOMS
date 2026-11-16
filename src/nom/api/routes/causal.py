"""故障原因推理 API 路由（F-DET-01，承接 GB/T 46129 6.3.4、7.3.1）。"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.causal_service import CausalService
from nom.domain.fault_localization import FaultCause, FaultLocalizationResult

__all__ = [
    "create_causal_router",
    "inject_causal_service",
]

_LOGGER = logging.getLogger("nom.api.causal")

# 运行时注入的服务实例
_causal_service: CausalService | None = None


def inject_causal_service(service: CausalService) -> None:
    """注入因果推理服务实例（由 bootstrap 调用）。"""
    global _causal_service
    _causal_service = service
    _LOGGER.info("因果推理服务已装配：%s", type(service).__name__)


# ---------------------------------------------------------------------------
# 请求/响应 Schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CausalInferRequest:
    """故障原因推理请求。"""

    equipment_id: str
    sensor_id: str
    fault_mode_code: str
    fault_mode_name: str
    fault_mode_severity: str
    fmea_code: str | None = None
    fmea_failure_mode: str | None = None
    fmea_failure_cause: str | None = None
    location: str = ""
    confidence: float = 0.5
    status: str = "confirmed"
    evidence: list[dict[str, Any]] = field(default_factory=list)
    quantification: dict[str, Any] | None = None
    feature_contributions: dict[str, float] | None = None


@dataclass(frozen=True, slots=True)
class CausalInferResponse:
    """故障原因推理响应。"""

    primary_cause: str
    secondary_causes: list[str]
    confidence: float
    physical_model_refs: list[str]
    suggested_actions: list[str]
    kb_refs: list[str]
    inferred_at: str


def create_causal_router() -> APIRouter:
    """创建因果推理路由。"""
    router = APIRouter(tags=["因果推理"])

    @router.post(
        "/api/causal/infer",
        response_model=Envelope,
        summary="故障原因推理",
        description="基于故障定位结果推理原因（F-DET-01，GB/T 46129 6.3.4/7.3.1）。",
    )
    async def infer_causes(data: CausalInferRequest) -> Envelope:
        """执行故障原因推理。"""
        if _causal_service is None:
            return Envelope.failure(
                503,
                message="因果推理服务未装配",
            )

        # 构建 FaultLocalizationResult
        from nom.domain.fault import FaultMode, Severity
        from nom.domain.fault_localization import EvidenceItem, FaultQuantification
        from nom.domain.fmea import FmeaEntry

        fault_mode = FaultMode(
            code=data.fault_mode_code,
            name_zh=data.fault_mode_name,
            applicable_categories=frozenset(),
            symptoms=(),
            causes=(),
            actions=(),
            severity=Severity(data.fault_mode_severity),
        )

        fmea_entry = None
        if data.fmea_code:
            fmea_entry = FmeaEntry(
                code=data.fmea_code,
                equipment_type="",
                failure_mode=data.fmea_failure_mode or "",
                failure_cause=data.fmea_failure_cause or "",
                failure_effect="",
                detection_method="",
                sensor_mapping=(),
                severity=5,
                occurrence=5,
                detection=5,
                status="approved",
                content_sha256="a" * 64,
            )

        evidence = tuple(
            EvidenceItem(
                source=e.get("source", "unknown"),
                key=e.get("key", ""),
                value=e.get("value", ""),
                weight=e.get("weight", 0.5),
            )
            for e in data.evidence
        )

        quantification = None
        if data.quantification:
            q = data.quantification
            quantification = FaultQuantification(
                degradation_score=q.get("degradation_score", 0.5),
                remaining_life_impact=q.get("remaining_life_impact", 0.3),
                severity_level=q.get("severity_level", "info"),
                confidence_lower=q.get("confidence_lower", 0.0),
                confidence_upper=q.get("confidence_upper", 1.0),
                contributing_factors=tuple(q.get("contributing_factors", [])),
            )

        result = FaultLocalizationResult(
            equipment_id=data.equipment_id,
            sensor_id=data.sensor_id,
            fault_mode=fault_mode,
            fmea_entry=fmea_entry,
            location=data.location,
            confidence=data.confidence,
            evidence=evidence,
            rule_version="1.0",
            generated_at=datetime.utcnow(),
            status=data.status,
            quantification=quantification,
        )

        # 推理原因
        try:
            cause = _causal_service.infer_causes(
                result,
                feature_contributions=data.feature_contributions,
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("原因推理失败")
            return Envelope.failure(500, message=f"原因推理失败：{exc}")

        return Envelope.success(_serialize_cause(cause))

    @router.get(
        "/api/causal/causes",
        response_model=Envelope,
        summary="查询历史推理结果",
        description="按定位结果 ID 查询历史推理结果（F-DET-01）。",
    )
    async def get_causes(
        result_id: str,
    ) -> Envelope:
        """按 result_id 查询历史推理结果。"""
        if _causal_service is None:
            return Envelope.failure(503, message="因果推理服务未装配")

        causes = _causal_service.get_causes_by_result(result_id)
        return Envelope.success(
            {
                "result_id": result_id,
                "count": len(causes),
                "causes": [_serialize_cause(c) for c in causes],
            }
        )

    return router


def _serialize_cause(c: FaultCause) -> dict[str, Any]:
    """序列化 FaultCause 为 JSON 友好的 dict。"""
    return {
        "primary_cause": c.primary_cause,
        "secondary_causes": list(c.secondary_causes),
        "confidence": c.confidence,
        "physical_model_refs": list(c.physical_model_refs),
        "suggested_actions": list(c.suggested_actions),
        "kb_refs": list(c.kb_refs),
        "inferred_at": c.inferred_at.isoformat(),
    }
