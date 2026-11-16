"""故障定位 API 路由（F-DIAG-01）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from nom.application.diagnostic_service import DiagnosticService, LocalizationQuery
from nom.domain.fault_localization import FaultLocalizationResult

router = APIRouter(prefix="", tags=["diagnostic"])


def _diagnostic_service(
    request: Any,
) -> DiagnosticService:  # pragma: no cover - injected by bootstrap
    return request.app.state.diagnostic_service


@router.post("/api/diagnostic/localize")
async def localize_fault(
    sensor_id: str = Query(..., description="测点 ID"),
    equipment_id: str = Query(..., description="设备 ID"),
    features_str: str = Query("", alias="features", description="特征键值对，逗号分隔 k:v"),
    quality: str = Query("good", description="数据质量 good/suspect/bad/missing/unknown"),
    hints: list[str] = Query([], alias="hint", description="额外症状提示"),
    ds: DiagnosticService = Depends(_diagnostic_service),
) -> dict[str, Any]:
    """执行故障定位。"""
    features: dict[str, float] = {}
    if features_str:
        for part in features_str.split(","):
            if ":" in part:
                k, v = part.split(":", 1)
                try:
                    features[k.strip()] = float(v)
                except ValueError:
                    pass

    query = LocalizationQuery(
        sensor_id=sensor_id,
        equipment_id=equipment_id,
        features=features,
        quality=quality,
        extra_hints=tuple(hints),
    )
    result = ds.localize_fault(query)
    return _serialize_result(result)


@router.get("/api/diagnostic/history")
async def diagnostic_history(
    equipment_id: str = Query(..., description="设备 ID"),
    limit: int = Query(50, ge=1, le=200),
    ds: DiagnosticService = Depends(_diagnostic_service),
) -> dict[str, Any]:
    """查询某设备的故障定位历史。"""
    results = ds.get_history(equipment_id, limit=limit)
    return {
        "equipment_id": equipment_id,
        "count": len(results),
        "items": [_serialize_result(r) for r in results],
    }


@router.get("/api/diagnostic/quantify")
async def quantify_fault(
    equipment_id: str = Query(..., description="设备 ID"),
    sensor_id: str = Query(..., description="测点 ID"),
    features_str: str = Query("", alias="features", description="特征键值对，逗号分隔 k:v"),
    quality: str = Query("good"),
    ds: DiagnosticService = Depends(_diagnostic_service),
) -> dict[str, Any]:
    """执行故障定位并返回量化结果。"""
    features: dict[str, float] = {}
    if features_str:
        for part in features_str.split(","):
            if ":" in part:
                k, v = part.split(":", 1)
                try:
                    features[k.strip()] = float(v)
                except ValueError:
                    pass
    query = LocalizationQuery(
        sensor_id=sensor_id, equipment_id=equipment_id, features=features, quality=quality
    )
    result = ds.localize_fault(query)
    return _serialize_result(result)


def _serialize_result(r: FaultLocalizationResult) -> dict[str, Any]:
    q = r.quantification
    return {
        "equipment_id": r.equipment_id,
        "sensor_id": r.sensor_id,
        "fault_mode": {
            "code": r.fault_mode.code,
            "name": r.fault_mode.name_zh,
            "severity": r.fault_mode.severity.value,
        },
        "fmea_entry": {
            "code": r.fmea_entry.code,
            "failure_mode": r.fmea_entry.failure_mode,
        }
        if r.fmea_entry
        else None,
        "location": r.location,
        "confidence": r.confidence,
        "status": r.status,
        "quantification": {
            "degradation_score": q.degradation_score,
            "remaining_life_impact": q.remaining_life_impact,
            "severity_level": q.severity_level,
            "confidence_interval": [q.confidence_lower, q.confidence_upper],
            "contributing_factors": list(q.contributing_factors),
            "is_severe": q.is_severe,
        }
        if q
        else None,
        "evidence": [
            {"source": e.source, "key": e.key, "value": e.value, "weight": e.weight}
            for e in r.evidence
        ],
        "rule_version": r.rule_version,
        "generated_at": r.generated_at.isoformat(),
    }
