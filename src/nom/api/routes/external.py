"""外部数据源管理 API（F-DATA-05、ADR-0010）。

只读数据源的清单与连接测试，不写回外部系统。
"""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode
from nom.application.external_service import ExternalService, ExternalServiceError

__all__ = ["create_external_router"]

_LOGGER = logging.getLogger("nom.api.external")


class SourceStatusOut(BaseModel):
    """外部数据源状态。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., description="数据源名称")
    type: str = Field(..., description="类型（dcs/third_party/file_drop）")
    endpoint: str = Field(..., description="连接端点")
    available: bool = Field(..., description="是否可用")
    quality_fallback: str = Field(..., description="质量位回退值")
    poll_interval_ms: int = Field(..., description="轮询间隔（毫秒）")
    whitelist_count: int = Field(..., description="白名单条目数")
    error: str | None = Field(None, description="异常说明")


class TestConnectionRequest(BaseModel):
    """连接测试请求。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., description="数据源名称")


class TestConnectionResponse(BaseModel):
    """连接测试响应。"""

    model_config = ConfigDict(extra="forbid")

    ok: bool = Field(..., description="是否成功")
    message: str = Field(..., description="结果说明")


class QueryDataRequest(BaseModel):
    """数据查询请求。"""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(..., description="数据源名称")
    equipment_id: str = Field(..., description="设备 ID")
    sensor_ids: list[str] = Field(default_factory=list, description="测点 ID（空=全部）")
    start: str = Field(..., description="起始时间 ISO 8601")
    end: str = Field(..., description="结束时间 ISO 8601")


class DataPointOut(BaseModel):
    """数据点输出。"""

    model_config = ConfigDict(extra="forbid")

    sensor_id: str
    metric: str
    observed_at: str
    value: float
    quality: str


class TelemetryBatchOut(BaseModel):
    """遥测数据批次输出。"""

    model_config = ConfigDict(extra="forbid")

    equipment_id: str
    window_start: str
    window_end: str
    points: list[DataPointOut] = Field(default_factory=list)
    quality_source: str = "absent"


def create_external_router(
    *,
    service: ExternalService,
) -> APIRouter:
    """创建外部数据源管理路由。"""
    router = APIRouter(tags=["外部数据源"], prefix="/api/external")

    @router.get(
        "/sources",
        summary="列出外部数据源",
        description="返回所有已配置外部数据源的状态。",
        response_model=Envelope,
    )
    async def list_sources(request: Request) -> Envelope:
        """列出外部数据源状态。"""
        statuses = service.list_sources()
        payload = [
            SourceStatusOut(
                name=s.name,
                type=s.type,
                endpoint=_mask_sensitive_endpoint(s.endpoint, s.type),
                available=s.available,
                quality_fallback=s.quality_fallback,
                poll_interval_ms=s.poll_interval_ms,
                whitelist_count=s.whitelist_count,
                error=s.error,
            ).model_dump()
            for s in statuses
        ]
        return Envelope.success(payload)

    @router.post(
        "/test-connection",
        summary="测试数据源连接",
        description="测试指定外部数据源的连接可用性。",
        response_model=Envelope,
    )
    async def test_connection(request: Request, body: TestConnectionRequest) -> Envelope:
        """测试数据源连接。"""
        ok, message = service.test_connection(body.name)
        if not ok:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message=message,
                data=TestConnectionResponse(ok=False, message=message).model_dump(),
            )
        return Envelope.success(TestConnectionResponse(ok=True, message=message).model_dump())

    @router.post(
        "/query",
        summary="查询外部数据",
        description="向指定外部数据源查询遥测数据（只读）。",
        response_model=Envelope,
    )
    async def query_data(request: Request, body: QueryDataRequest) -> Envelope:
        """查询外部数据。"""
        try:
            start_dt = datetime.fromisoformat(body.start.replace("Z", "+00:00"))
            end_dt = datetime.fromisoformat(body.end.replace("Z", "+00:00"))
        except ValueError as exc:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message=f"时间格式非法：{exc}",
            )

        try:
            batch = service.query(
                body.source,
                body.equipment_id,
                tuple(body.sensor_ids),
                start_dt,
                end_dt,
            )
        except ExternalServiceError as exc:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message=exc.message,
                detail=exc.detail,
            )

        payload = TelemetryBatchOut(
            equipment_id=batch.equipment_id,
            window_start=batch.window_start.isoformat(),
            window_end=batch.window_end.isoformat(),
            points=[
                DataPointOut(
                    sensor_id=p.sensor_id,
                    metric=p.metric,
                    observed_at=p.observed_at.isoformat(),
                    value=p.value,
                    quality=p.quality,
                )
                for p in batch.points
            ],
            quality_source=batch.quality_source,
        )
        return Envelope.success(payload.model_dump())

    return router


def _mask_sensitive_endpoint(endpoint: str, source_type: str) -> str:
    """脱敏端点中的认证信息（不暴露 token）。"""
    if source_type == "third_party":
        # 移除 URL 中的 user:info 部分
        if "@" in endpoint:
            scheme, rest = endpoint.split("://", 1) if "://" in endpoint else ("", endpoint)
            if "@" in rest:
                host_path = rest.split("@", 1)[1]
                return f"{scheme}://***@{host_path}" if scheme else f"***@{host_path}"
    return endpoint
