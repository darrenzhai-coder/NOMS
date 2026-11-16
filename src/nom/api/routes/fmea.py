"""FMEA 只读 API 路由（F-FMEA-01、GB/T 46129 6.1.1.1）。

接口仅允许 GET/HEAD，写方法返回 405；不提供在线编辑。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from nom.api.schemas.envelope import Envelope
from nom.application.fmea_service import FmeaService

__all__ = ["create_fmea_router"]


def create_fmea_router(service: FmeaService) -> APIRouter:
    """创建 FMEA 只读路由。"""
    router = APIRouter(tags=["FMEA"])

    @router.get(
        "/api/fmea",
        response_model=Envelope,
        summary="查询 FMEA 条目列表",
        description="返回所有已批准条目；可选按设备类型过滤。",
    )
    async def list_fmea(request: Request) -> Envelope:
        equipment_type = request.query_params.get("equipment_type")
        if equipment_type:
            entries = service.get_entries_by_equipment_type(equipment_type)
        else:
            entries = service.get_all_approved()
        return Envelope.success(data=[_serialize_entry(e) for e in entries])

    @router.get(
        "/api/fmea/{code}",
        response_model=Envelope,
        summary="查询 FMEA 条目详情",
        description="按 code 查询；draft 条目返回 404。",
    )
    async def get_fmea(code: str) -> Envelope:
        entry = service.get_approved_entry(code)
        if entry is None:
            raise HTTPException(status_code=404, detail=f"FMEA 条目不存在或为草稿: {code}")
        return Envelope.success(data=_serialize_entry(entry))

    @router.get(
        "/api/fmea/draft",
        response_model=Envelope,
        summary="查询草稿条目（只读展示）",
        description="返回所有 draft 状态条目。",
    )
    async def list_draft(_request: Request) -> Envelope:
        entries = service.get_all_draft()
        return Envelope.success(data=[_serialize_entry(e) for e in entries])

    return router


def _serialize_entry(entry) -> dict:
    """序列化 FMEA 条目为字典。"""
    return {
        "code": entry.code,
        "equipment_type": entry.equipment_type,
        "failure_mode": entry.failure_mode,
        "failure_cause": entry.failure_cause,
        "failure_effect": entry.failure_effect,
        "detection_method": entry.detection_method,
        "sensor_mapping": [
            {
                "metric": s.metric,
                "unit": s.unit,
                "sampling_seconds": s.sampling_seconds,
                "range_min": s.range_min,
                "range_max": s.range_max,
                "description": s.description,
            }
            for s in entry.sensor_mapping
        ],
        "severity": entry.severity,
        "occurrence": entry.occurrence,
        "detection": entry.detection,
        "rpn": entry.rpn(),
        "status": entry.status.value,
        "content_sha256": entry.content_sha256,
        "version": entry.version,
        "fault_mode_codes": list(entry.fault_mode_codes),
        "updated_at": entry.updated_at.isoformat() if entry.updated_at else None,
    }
