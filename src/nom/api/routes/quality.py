"""质量门 API 路由（F-EQ-03、GB/T 46129—2025 6.1.3.1）。

提供质量门自检与质量统计接口。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode
from nom.application.quality_service import QualityService

__all__ = [
    "create_quality_router",
    "inject_quality_service",
]

_LOGGER = logging.getLogger("nom.api.quality")


@dataclass(frozen=True, slots=True)
class QualityStatsResponse:
    """质量统计响应。"""

    equipment_id: str
    window_start: str
    window_end: str
    total_points: int
    good_count: int
    suspect_count: int
    bad_count: int
    unknown_count: int
    missing_count: int
    issues: list[str]
    ok_rate: float
    pass_rate: float
    rule_version: str


@dataclass(frozen=True, slots=True)
class QualityCheckRequest:
    """质量门自检请求。"""

    equipment_id: str
    sensor_ids: list[str]
    window_start: str
    window_end: str


@dataclass(frozen=True, slots=True)
class QualityCheckResponse:
    """质量门自检响应。"""

    equipment_id: str
    generated_at: str
    total_points: int
    good_count: int
    suspect_count: int
    bad_count: int
    issues: list[str]


# 运行时注入的质量服务实例
_quality_service: QualityService | None = None


def create_quality_router() -> APIRouter:
    """创建质量门路由。"""
    router = APIRouter(tags=["质量门"])

    @router.get(
        "/api/quality/stats",
        response_model=Envelope,
        summary="获取质量统计",
        description="返回指定设备在时间窗口内的质量统计摘要。",
    )
    async def quality_stats(
        equipment_id: str,
        window_start: str,
        window_end: str,
    ) -> Envelope:
        """获取质量统计。"""
        if _quality_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="质量服务未装配",
            )

        try:
            start_dt = datetime.fromisoformat(window_start)
            end_dt = datetime.fromisoformat(window_end)
        except ValueError as exc:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message=f"时间格式错误：{exc}",
            )

        try:
            stats = _quality_service.get_stats(
                equipment_id=equipment_id,
                window_start=start_dt,
                window_end=end_dt,
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("获取质量统计失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"获取质量统计失败：{exc}",
            )

        return Envelope.success(
            QualityStatsResponse(
                equipment_id=stats.equipment_id,
                window_start=stats.window_start.isoformat(),
                window_end=stats.window_end.isoformat(),
                total_points=stats.total_points,
                good_count=stats.good_count,
                suspect_count=stats.suspect_count,
                bad_count=stats.bad_count,
                unknown_count=stats.unknown_count,
                missing_count=stats.missing_count,
                issues=[issue.value for issue in stats.issues],
                ok_rate=stats.ok_rate,
                pass_rate=stats.pass_rate,
                rule_version=stats.rule_version,
            )
        )

    @router.post(
        "/api/quality/check",
        response_model=Envelope,
        summary="质量门自检",
        description="对指定设备的数据批次执行质量门自检。",
    )
    async def quality_check(
        equipment_id: str,
        sensor_ids: list[str],
        window_start: str,
        window_end: str,
    ) -> Envelope:
        """执行质量门自检。"""
        if _quality_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="质量服务未装配",
            )

        try:
            start_dt = datetime.fromisoformat(window_start)
            end_dt = datetime.fromisoformat(window_end)
        except ValueError as exc:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message=f"时间格式错误：{exc}",
            )

        # 构造模拟批次（实际应从数据源查询）
        from nom.ports.data_source import TelemetryBatch

        batch = TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start_dt,
            window_end=end_dt,
            points=(),
        )

        try:
            report = _quality_service.check_quality(
                batch=batch,
                sensors=(),
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("质量门自检失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"质量门自检失败：{exc}",
            )

        return Envelope.success(
            QualityCheckResponse(
                equipment_id=report.equipment_id,
                generated_at=report.generated_at.isoformat(),
                total_points=report.size(),
                good_count=report.good_count,
                suspect_count=report.suspect_count,
                bad_count=report.bad_count,
                issues=[issue.value for result in report.results for issue in result.issues],
            )
        )

    return router


def inject_quality_service(service: QualityService) -> None:
    """注入质量服务实例（由 bootstrap 调用）。"""
    global _quality_service
    _quality_service = service
    _LOGGER.info("质量服务已装配：%s", type(service).__name__)
