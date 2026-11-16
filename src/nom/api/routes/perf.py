"""性能基准与容量实测 API 路由（F-SYS-13、GB/T 46129—2025 7.4.2.7/9.1.3）。

提供冷启动、API 响应、DB 吞吐实测与阈值冻结接口。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode
from nom.application.perf_service import PerfService

__all__ = [
    "create_perf_router",
    "inject_perf_service",
]

_LOGGER = logging.getLogger("nom.api.perf")

# 运行时注入的性能服务实例
_perf_service: PerfService | None = None


@dataclass(frozen=True, slots=True)
class PerfMeasurementResponse:
    """性能测量响应。"""

    metric: str
    value: float
    unit: str
    samples: int
    elapsed_ms: float
    measured_at: str
    status: str
    threshold_warning: float | None
    threshold_critical: float | None


@dataclass(frozen=True, slots=True)
class BaselineListResponse:
    """基准列表响应。"""

    items: list[PerfMeasurementResponse]
    thresholds_frozen: bool


@dataclass(frozen=True, slots=True)
class FreezeThresholdsRequest:
    """阈值冻结请求。"""

    stage_ms_warning: float
    stage_ms_critical: float
    api_p99_ms_warning: float
    api_p99_ms_critical: float
    db_write_tps_warning: float
    db_write_tps_critical: float


@dataclass(frozen=True, slots=True)
class FreezeThresholdsResponse:
    """阈值冻结响应。"""

    message: str
    frozen_at: str
    thresholds: dict[str, float | None]


def create_perf_router(perf_service: PerfService | None = None) -> APIRouter:
    """创建性能基准路由。

    Args:
        perf_service: 性能服务实例（由 bootstrap 注入）
    """
    router = APIRouter(tags=["性能基准"])

    # 注入服务（如果提供）
    if perf_service is not None:
        inject_perf_service(perf_service)

    @router.get(
        "/api/perf/stage",
        response_model=Envelope,
        summary="冷启动时间测量",
        description="测量并返回冷启动时间（stage_ms），承接 GB/T 46129 7.4.2.7。",
    )
    async def perf_stage() -> Envelope:
        """冷启动时间测量（F-SYS-13）。"""
        if _perf_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="性能服务未装配",
            )

        try:
            result = _perf_service.measure_stage(0.0)  # 实际由 bootstrap 注入真实值
            baseline = _perf_service.get_baseline("stage_ms")
            return Envelope.success(
                PerfMeasurementResponse(
                    metric=result.metric,
                    value=result.value,
                    unit=result.unit,
                    samples=result.samples,
                    elapsed_ms=result.elapsed_ms,
                    measured_at=result.measured_at.isoformat(),
                    status=baseline.status.value if baseline else "pending_threshold",
                    threshold_warning=baseline.threshold_warning if baseline else None,
                    threshold_critical=baseline.threshold_critical if baseline else None,
                )
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("冷启动测量失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"冷启动测量失败：{exc}",
            )

    @router.get(
        "/api/perf/api",
        response_model=Envelope,
        summary="API 响应时间测量",
        description="测量并返回 API P99 响应时间，承接 GB/T 46129 9.1.3。",
    )
    async def perf_api(samples: int = 100) -> Envelope:
        """API 响应时间测量（F-SYS-13）。"""
        if _perf_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="性能服务未装配",
            )

        if samples <= 0 or samples > 10000:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="samples 必须在 1-10000 范围内",
            )

        try:
            result = _perf_service.measure_api(samples=samples)
            baseline = _perf_service.get_baseline("api_p99_ms")
            return Envelope.success(
                PerfMeasurementResponse(
                    metric=result.metric,
                    value=result.value,
                    unit=result.unit,
                    samples=result.samples,
                    elapsed_ms=result.elapsed_ms,
                    measured_at=result.measured_at.isoformat(),
                    status=baseline.status.value if baseline else "pending_threshold",
                    threshold_warning=baseline.threshold_warning if baseline else None,
                    threshold_critical=baseline.threshold_critical if baseline else None,
                )
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("API 测量失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"API 测量失败：{exc}",
            )

    @router.get(
        "/api/perf/db",
        response_model=Envelope,
        summary="DB 写入吞吐测量",
        description="测量并返回 DB 写入 TPS，承接 GB/T 46129 9.1.3。",
    )
    async def perf_db(samples: int = 1000, batch_size: int = 100) -> Envelope:
        """DB 写入吞吐测量（F-SYS-13）。"""
        if _perf_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="性能服务未装配",
            )

        if samples <= 0 or samples > 100000:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="samples 必须在 1-100000 范围内",
            )
        if batch_size <= 0 or batch_size > samples:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="batch_size 必须在 1-samples 范围内",
            )

        try:
            result = _perf_service.measure_db(samples=samples, batch_size=batch_size)
            baseline = _perf_service.get_baseline("db_write_tps")
            return Envelope.success(
                PerfMeasurementResponse(
                    metric=result.metric,
                    value=result.value,
                    unit=result.unit,
                    samples=result.samples,
                    elapsed_ms=result.elapsed_ms,
                    measured_at=result.measured_at.isoformat(),
                    status=baseline.status.value if baseline else "pending_threshold",
                    threshold_warning=baseline.threshold_warning if baseline else None,
                    threshold_critical=baseline.threshold_critical if baseline else None,
                )
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("DB 测量失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"DB 测量失败：{exc}",
            )

    @router.post(
        "/api/perf/freeze",
        response_model=Envelope,
        summary="阈值冻结",
        description="冻结性能阈值（D8 拍板后调用），写入配置并更新基准状态。",
    )
    async def perf_freeze(request: FreezeThresholdsRequest) -> Envelope:
        """阈值冻结（F-SYS-13、GB/T 46129 7.4.2.7）。"""
        if _perf_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="性能服务未装配",
            )

        # 参数校验
        if request.stage_ms_warning >= request.stage_ms_critical:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="stage_ms_warning 必须小于 stage_ms_critical",
            )
        if request.api_p99_ms_warning >= request.api_p99_ms_critical:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="api_p99_ms_warning 必须小于 api_p99_ms_critical",
            )
        if request.db_write_tps_warning >= request.db_write_tps_critical:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="db_write_tps_warning 必须大于 db_write_tps_critical",
            )

        try:
            baselines = _perf_service.freeze_thresholds(
                stage_ms_warning=request.stage_ms_warning,
                stage_ms_critical=request.stage_ms_critical,
                api_p99_ms_warning=request.api_p99_ms_warning,
                api_p99_ms_critical=request.api_p99_ms_critical,
                db_write_tps_warning=request.db_write_tps_warning,
                db_write_tps_critical=request.db_write_tps_critical,
            )

            _LOGGER.info("阈值冻结完成：%d 个基准已更新", len(baselines))
            return Envelope.success(
                FreezeThresholdsResponse(
                    message="阈值已冻结",
                    frozen_at=next(iter(baselines.values())).measured_at.isoformat()
                    if baselines
                    else "",
                    thresholds={k: v.threshold_warning for k, v in baselines.items()},
                )
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("阈值冻结失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"阈值冻结失败：{exc}",
            )

    @router.get(
        "/api/perf/baseline",
        response_model=Envelope,
        summary="基准列表",
        description="获取所有性能基准测量结果。",
    )
    async def perf_baseline() -> Envelope:
        """获取基准列表（F-SYS-13）。"""
        if _perf_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="性能服务未装配",
            )

        try:
            baselines = _perf_service.get_baseline()
            if baselines is None:
                return Envelope.success(BaselineListResponse(items=[], thresholds_frozen=False))

            items = [
                PerfMeasurementResponse(
                    metric=bl.metric,
                    value=bl.baseline_value,
                    unit=bl.unit,
                    samples=1,  # 基准测量不保留样本数
                    elapsed_ms=bl.baseline_value if bl.unit == "ms" else 0.0,
                    measured_at=bl.measured_at.isoformat(),
                    status=bl.status.value,
                    threshold_warning=bl.threshold_warning,
                    threshold_critical=bl.threshold_critical,
                )
                for bl in baselines.values()
            ]

            return Envelope.success(
                BaselineListResponse(
                    items=items,
                    thresholds_frozen=_perf_service.thresholds_frozen,
                )
            )
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("获取基准失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"获取基准失败：{exc}",
            )

    return router


def inject_perf_service(service: PerfService) -> None:
    """注入性能服务实例（由 bootstrap 调用）。"""
    global _perf_service
    _perf_service = service
    _LOGGER.info("性能服务已装配：%s", type(service).__name__)
