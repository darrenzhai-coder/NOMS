"""RUL 不确定度量化 API 路由（F-RUL-01、GB/T 46129—2025 6.4.4）。

提供 RUL 估计与不确定度量化接口。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode
from nom.application.rul_service import RulEstimateRequest, RulService

__all__ = [
    "create_rul_router",
    "inject_rul_service",
]

_LOGGER = logging.getLogger("nom.api.rul")

# 运行时注入的 RUL 服务实例
_rul_service: RulService | None = None


@dataclass(frozen=True, slots=True)
class RulEstimateResponse:
    """RUL 估计响应。"""

    value_hours: float | None
    confidence_lower: float | None
    confidence_upper: float | None
    uncertainty_method: str
    data_quality: str
    is_reliable: bool
    effective_at: str
    expires_at: str


@dataclass(frozen=True, slots=True)
class RulEffectivenessResponse:
    """RUL 有效性评估响应。"""

    interval_coverage: float
    mean_absolute_error: float
    root_mean_squared_error: float
    bias: float
    mean_interval_width: float
    sample_count: int


def create_rul_router() -> APIRouter:
    """创建 RUL 路由。"""
    router = APIRouter(tags=["RUL 预测"])

    @router.get(
        "/api/rul/estimate",
        response_model=Envelope,
        summary="RUL 估计",
        description="基于退化度与特征计算 RUL 点估计与置信区间。无 run-to-failure 数据时返回不可估计。",
    )
    async def rul_estimate(
        equipment_id: str,
        degradation_score: float,
        features: list[float] | None = None,
        baseline: list[float] | None = None,
    ) -> Envelope:
        """RUL 估计（F-RUL-01、6.4.4）。"""
        if _rul_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="RUL 服务未装配",
            )

        if not equipment_id.strip():
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="equipment_id 不能为空",
            )

        if not (0.0 <= degradation_score <= 1.0):
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="degradation_score 必须在 [0, 1] 范围内",
            )

        try:
            request = RulEstimateRequest(
                equipment_id=equipment_id,
                degradation_score=degradation_score,
                features=tuple(features) if features else (),
                baseline=tuple(baseline) if baseline else (),
            )
            result = _rul_service.estimate(request)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("RUL 估计失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"RUL 估计失败：{exc}",
            )

        return Envelope.success(
            RulEstimateResponse(
                value_hours=result.value_hours,
                confidence_lower=result.confidence_lower,
                confidence_upper=result.confidence_upper,
                uncertainty_method=result.uncertainty_method.value,
                data_quality=result.data_quality.value,
                is_reliable=result.is_reliable,
                effective_at=result.effective_at.isoformat(),
                expires_at=result.expires_at.isoformat(),
            )
        )

    @router.get(
        "/api/rul/uncertainty",
        response_model=Envelope,
        summary="RUL 不确定度量化",
        description="评估 RUL 预测有效性，返回区间覆盖率、MAE、RMSE 等指标。",
    )
    async def rul_uncertainty(
        predictions: list[list[float]] | None = None,
        actuals: list[float] | None = None,
    ) -> Envelope:
        """RUL 不确定度量化与有效性评估（F-RUL-01、6.4.4）。"""
        if _rul_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="RUL 服务未装配",
            )

        if not predictions or not actuals:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="predictions 和 actuals 不能为空",
            )

        try:
            # 转换预测格式
            pred_tuples = tuple((p[0], p[1], p[2]) for p in predictions if len(p) >= 3)
            actuals_tuple = tuple(actuals)

            result = _rul_service.evaluate_effectiveness(pred_tuples, actuals_tuple)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("RUL 有效性评估失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"RUL 有效性评估失败：{exc}",
            )

        return Envelope.success(
            RulEffectivenessResponse(
                interval_coverage=result.interval_coverage,
                mean_absolute_error=result.mean_absolute_error,
                root_mean_squared_error=result.root_mean_squared_error,
                bias=result.bias,
                mean_interval_width=result.mean_interval_width,
                sample_count=result.sample_count,
            )
        )

    return router


def inject_rul_service(service: RulService) -> None:
    """注入 RUL 服务实例（由 bootstrap 调用）。"""
    global _rul_service
    _rul_service = service
    _LOGGER.info("RUL 服务已装配：%s", type(service).__name__)
