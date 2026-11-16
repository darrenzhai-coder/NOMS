"""运维数据 REST 路由（F-DATA-06，GB/T 46129 6.2.3）。

GET /api/operations?equipment_id=xxx&from=...&to=...
POST /api/operations
GET /api/operations/{id}
GET /api/equipment/{id}/lifecycle
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from nom.api.schemas.envelope import Envelope
from nom.application.errors import AppError, ErrorCode
from nom.application.operations_service import OperationsService, RecordQuery

__all__ = ["create_operations_router"]

_LOGGER = logging.getLogger("nom.api.operations")


# ---------------------------------------------------------------------------
# Pydantic 请求/响应模型
# ---------------------------------------------------------------------------


class _CreateRecordRequest(BaseModel):
    """创建运维记录请求（按 type 路由到不同聚合根）。"""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(
        ...,
        description="记录类型：maintenance / inspection / spare_part / lubrication",
    )
    equipment_id: str = Field(..., min_length=1)
    type: str = Field(..., description="子类型，如 preventive / daily / in_stock / routine")
    recorded_at: str = Field(..., description="ISO8601 时间")
    operator_id: str = Field(..., min_length=1)
    content: dict[str, Any] = Field(default_factory=dict, description="结构化内容")
    attachments: list[str] = Field(default_factory=list, description="附件路径列表")
    source: str = Field(default="manual", description="来源：manual / import / integrated")


class _LifecycleResponse(BaseModel):
    """生命周期响应。"""

    model_config = ConfigDict(extra="forbid")

    installed_at: str | None = None
    commissioned_at: str | None = None
    decommissioned_at: str | None = None
    operating_hours: int = 0
    last_overhaul_at: str | None = None


def _parse_iso(value: str) -> datetime:
    """解析 ISO8601 时间，强制带时区。"""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def _iso_str(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _record_to_dict(record: Any) -> dict[str, Any]:
    """把聚合根转为可序列化 dict。"""
    content = record.content
    return {
        "id": record.id,
        "equipment_id": record.equipment_id,
        "type": record.type.value,
        "recorded_at": record.recorded_at.isoformat(),
        "operator_id": record.operator_id,
        "content": content.__dict__,
        "attachments": record.attachments,
        "status": record.status.value,
        "source": record.source.value,
        "content_sha256": record.content_sha256,
    }


# ---------------------------------------------------------------------------
# 路由工厂
# ---------------------------------------------------------------------------


def create_operations_router(service: OperationsService) -> APIRouter:
    """创建运维数据路由。"""
    router = APIRouter(tags=["运维数据"])

    @router.get(
        "/api/operations",
        response_model=Envelope,
        summary="查询运维记录",
        description="按设备 + 时间窗口查询；关联缺失返回空列表，质量位记 missing。",
    )
    async def list_operations(
        request: Request,
        equipment_id: str = Query(..., min_length=1, description="设备 ID"),
        from_time: str | None = Query(None, alias="from", description="起始时间 ISO8601"),
        to_time: str | None = Query(None, alias="to", description="结束时间 ISO8601"),
        kind: str = Query(
            "all", description="类型过滤：all / maintenance / inspection / spare_part / lubrication"
        ),
    ) -> Envelope:
        from_dt = _parse_iso(from_time) if from_time else None
        to_dt = _parse_iso(to_time) if to_time else None
        query = RecordQuery(
            equipment_id=equipment_id,
            from_time=from_dt,
            to_time=to_dt,
        )

        items: list[dict] = []
        if kind in ("all", "maintenance"):
            items.extend(_record_to_dict(r) for r in service.list_maintenance(query))
        if kind in ("all", "inspection"):
            items.extend(_record_to_dict(r) for r in service.list_inspection(query))
        if kind in ("all", "spare_part"):
            items.extend(_record_to_dict(r) for r in service.list_spare_part(query))
        if kind in ("all", "lubrication"):
            items.extend(_record_to_dict(r) for r in service.list_lubrication(query))

        # 按 recorded_at 排序
        items.sort(key=lambda x: x["recorded_at"])
        return Envelope.success(
            data={"items": items, "total": len(items)},
            message="ok" if items else "无匹配记录（关联缺失，质量位记 missing）",
        )

    @router.post(
        "/api/operations",
        response_model=Envelope,
        summary="创建运维记录",
        description="按 kind 路由到对应聚合根；写入时自动更新 lifecycle.operating_hours。",
    )
    async def create_record(
        request: Request,
        response: Response,
        body: _CreateRecordRequest,
    ) -> Envelope:
        try:
            recorded_at = _parse_iso(body.recorded_at)
        except ValueError as exc:
            raise AppError(ErrorCode.BAD_REQUEST, f"recorded_at 格式错误：{exc}") from exc

        if body.kind == "maintenance":
            record = service.create_maintenance(
                equipment_id=body.equipment_id,
                type=body.type,
                recorded_at=recorded_at,
                operator_id=body.operator_id,
                content=body.content,
                attachments=body.attachments,
                source=body.source,
            )
        elif body.kind == "inspection":
            record = service.create_inspection(
                equipment_id=body.equipment_id,
                type=body.type,
                recorded_at=recorded_at,
                operator_id=body.operator_id,
                content=body.content,
                attachments=body.attachments,
                source=body.source,
            )
        elif body.kind == "spare_part":
            record = service.create_spare_part(
                equipment_id=body.equipment_id,
                type=body.type,
                recorded_at=recorded_at,
                operator_id=body.operator_id,
                content=body.content,
                attachments=body.attachments,
                source=body.source,
            )
        elif body.kind == "lubrication":
            record = service.create_lubrication(
                equipment_id=body.equipment_id,
                type=body.type,
                recorded_at=recorded_at,
                operator_id=body.operator_id,
                content=body.content,
                attachments=body.attachments,
                source=body.source,
            )
        else:
            raise AppError(ErrorCode.BAD_REQUEST, f"未知 kind：{body.kind}")

        response.status_code = 201
        return Envelope.success(data=_record_to_dict(record), message="已创建")

    @router.get(
        "/api/operations/{record_id}",
        response_model=Envelope,
        summary="查询单条运维记录",
        description="按 ID 查询；返回 404 表示不存在。",
    )
    async def get_record(record_id: str) -> Envelope:
        for getter in (
            lambda: service.get_maintenance(record_id),
            lambda: service.get_inspection(record_id),
            lambda: service.get_spare_part(record_id),
            lambda: service.get_lubrication(record_id),
        ):
            record = getter()
            if record is not None:
                return Envelope.success(data=_record_to_dict(record))
        raise AppError(ErrorCode.NOT_FOUND, "运维记录不存在")

    @router.get(
        "/api/equipment/{equipment_id}/lifecycle",
        response_model=Envelope,
        summary="查询设备生命周期",
        description="返回生命周期元数据；未登记返回 None 字段。",
    )
    async def get_equipment_lifecycle(equipment_id: str) -> Envelope:
        lifecycle = service.get_lifecycle(equipment_id)
        if lifecycle is None:
            return Envelope.success(
                data={"operating_hours": 0},
                message="未登记生命周期元数据",
            )
        return Envelope.success(
            data=_LifecycleResponse(
                installed_at=_iso_str(lifecycle.installed_at),
                commissioned_at=_iso_str(lifecycle.commissioned_at),
                decommissioned_at=_iso_str(lifecycle.decommissioned_at),
                operating_hours=lifecycle.operating_hours,
                last_overhaul_at=_iso_str(lifecycle.last_overhaul_at),
            ).model_dump()
        )

    return router
