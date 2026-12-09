"""设备健康/遥测/质量契约端点（主文档 §6.3）。

只读演示数据；三态结论附带 ``status`` 与 ``computedAt``，不生成控制指令。
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Query

from nom.api.schemas.envelope import Envelope
from nom.application.equipment_demo import (
    health_snapshot,
    parse_iso_utc,
    quality_series,
    telemetry_series,
)
from nom.application.errors import AppError, ErrorCode
from nom.ports.clock import Clock

__all__ = ["create_equipment_ext_router"]


def _parse_range(from_: str, to: str) -> tuple[datetime, datetime]:
    """解析 ``from``/``to``；非法格式返回 400。"""
    try:
        start = parse_iso_utc(from_)
        end = parse_iso_utc(to)
    except ValueError as exc:
        raise AppError(ErrorCode.BAD_REQUEST, f"时间参数非法：{exc}") from exc
    return start, end


def _parse_metrics(metrics: str | None) -> tuple[str, ...] | None:
    """解析逗号分隔的指标名；空值返回 ``None``（表示全部）。"""
    if not metrics:
        return None
    names = tuple(item.strip() for item in metrics.split(",") if item.strip())
    return names or None


def create_equipment_ext_router(*, clock: Clock, min_valid_sensors: int) -> APIRouter:
    """创建设备契约端点路由（路径不带 ``/api`` 前缀）。"""
    router = APIRouter(tags=["设备"])

    @router.get(
        "/equipment/{equipment_id}/health",
        response_model=Envelope,
        summary="设备健康快照",
    )
    async def equipment_health(equipment_id: str) -> Envelope:
        """返回健康分、等级、趋势方向与三态结论。"""
        snapshot = health_snapshot(
            equipment_id,
            now=clock.now_utc(),
            min_valid_sensors=min_valid_sensors,
        )
        if snapshot is None:
            raise AppError(ErrorCode.NOT_FOUND, f"设备不存在：{equipment_id}")
        return Envelope.success(
            data={
                "score": snapshot.score,
                "level": snapshot.level,
                "trend": snapshot.trend,
                "trendDirection": snapshot.trend_direction,
                "confidence": snapshot.confidence,
                "status": snapshot.status,
                "computedAt": snapshot.computed_at.isoformat(),
            },
            message="成功",
        )

    @router.get(
        "/equipment/{equipment_id}/telemetry",
        response_model=Envelope,
        summary="设备遥测序列",
    )
    async def equipment_telemetry(
        equipment_id: str,
        from_: str = Query(..., alias="from", description="起始时间（ISO 8601）"),
        to: str = Query(..., description="结束时间（ISO 8601）"),
        metrics: str | None = Query(None, description="指标名，逗号分隔；缺省表示全部"),
    ) -> Envelope:
        """按时间窗返回遥测点；超过 500 点时截断。"""
        start, end = _parse_range(from_, to)
        samples = telemetry_series(
            equipment_id,
            start=start,
            end=end,
            metrics=_parse_metrics(metrics),
        )
        if samples is None:
            raise AppError(ErrorCode.NOT_FOUND, f"设备不存在：{equipment_id}")
        return Envelope.success(
            data=[
                {
                    "observedAt": sample.observed_at.isoformat(),
                    "metric": sample.metric,
                    "value": sample.value,
                    "quality": sample.quality,
                    "unit": sample.unit,
                }
                for sample in samples
            ],
            message="成功",
        )

    @router.get(
        "/equipment/{equipment_id}/quality",
        response_model=Envelope,
        summary="设备测点质量位",
    )
    async def equipment_quality(
        equipment_id: str,
        from_: str = Query(..., alias="from", description="起始时间（ISO 8601）"),
        to: str = Query(..., description="结束时间（ISO 8601）"),
    ) -> Envelope:
        """返回传感器质量位记录（五值枚举，ADR-0007）。"""
        start, end = _parse_range(from_, to)
        records = quality_series(equipment_id, start=start, end=end)
        if records is None:
            raise AppError(ErrorCode.NOT_FOUND, f"设备不存在：{equipment_id}")
        return Envelope.success(
            data=[
                {
                    "sensorId": record.sensor_id,
                    "observedAt": record.observed_at.isoformat(),
                    "grade": record.grade,
                    "reasons": list(record.reasons),
                }
                for record in records
            ],
            message="成功",
        )

    return router
