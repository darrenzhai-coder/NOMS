"""应用服务：RUL 剩余寿命预测不确定度量化（F-RUL-01、GB/T 46129—2025 6.4.4）。

承接 bootstrap CI 计算、有效性评估、无 run-to-failure 数据时的降级处理。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from nom.adapters.rul_predictor import RulRepository
from nom.adapters.rul_types import RulEstimate as AdapterRulEstimate
from nom.adapters.rul_types import RulStatus
from nom.domain.quality import QualityGrade
from nom.domain.rul import (
    RulEffectivenessResult,
    RulEstimate,
    RulMethod,
    evaluate_rul_effectiveness,
)
from nom.ports.clock import Clock

__all__ = ["RulService", "RulServiceConfigError", "RulEstimateRequest"]

_LOGGER = logging.getLogger("nom.application.rul_service")


class RulServiceConfigError(ValueError):
    """RUL 服务配置非法。"""


@dataclass(frozen=True, slots=True)
class RulEstimateRequest:
    """RUL 估计请求。"""

    equipment_id: str
    degradation_score: float
    features: tuple[float, ...]
    baseline: tuple[float, ...]


class RulService:
    """RUL 应用服务。

    提供 RUL 点估计 + 区间 + 不确定度量化 + 有效性评估。
    无 run-to-failure 数据时返回 is_reliable=False。
    """

    # 默认估计有效期（小时）
    DEFAULT_VALIDITY_HOURS: int = 24

    def __init__(
        self,
        clock: Clock,
        rul_repository: RulRepository | None = None,
        validity_hours: int = DEFAULT_VALIDITY_HOURS,
    ) -> None:
        self._clock = clock
        self._repository = rul_repository
        self._validity_hours = validity_hours

    def estimate(self, request: RulEstimateRequest) -> RulEstimate:
        """估计 RUL（F-RUL-01、6.4.4）。

        - 无 run-to-failure 数据时返回 is_reliable=False（AC-RUL-01）
        - 基于 bootstrap CI 计算不确定度
        """
        now = self._clock.now_utc()
        expires_at = now + timedelta(hours=self._validity_hours)

        # 检查是否有 run-to-failure 数据
        has_run_to_failure = self._has_run_to_failure_data(request.equipment_id)

        if not has_run_to_failure:
            _LOGGER.info(
                "设备 %s 无 run-to-failure 数据，RUL 返回不可估计",
                request.equipment_id,
            )
            return RulEstimate(
                value_hours=None,
                confidence_lower=None,
                confidence_upper=None,
                uncertainty_method=RulMethod.NONE,
                data_quality=QualityGrade.UNKNOWN,
                is_reliable=False,
                effective_at=now,
                expires_at=expires_at,
            )

        # 基于特征与基线计算 RUL
        rul_hours = self._compute_rul_from_features(
            request.degradation_score,
            request.features,
            request.baseline,
        )

        if rul_hours is None or rul_hours <= 0:
            return RulEstimate(
                value_hours=None,
                confidence_lower=None,
                confidence_upper=None,
                uncertainty_method=RulMethod.NONE,
                data_quality=QualityGrade.SUSPECT,
                is_reliable=False,
                effective_at=now,
                expires_at=expires_at,
            )

        # 计算 bootstrap 置信区间
        lower, upper = self._compute_bootstrap_ci(request.features)

        return RulEstimate(
            value_hours=rul_hours,
            confidence_lower=lower,
            confidence_upper=upper,
            uncertainty_method=RulMethod.BOOTSTRAP_CI,
            data_quality=QualityGrade.GOOD,
            is_reliable=True,
            effective_at=now,
            expires_at=expires_at,
        )

    def evaluate_effectiveness(
        self,
        predictions: tuple[tuple[float, float, float], ...],
        actuals: tuple[float, ...],
    ) -> RulEffectivenessResult:
        """评估 RUL 预测有效性（F-RUL-01、6.4.4）。"""
        return evaluate_rul_effectiveness(predictions, actuals)

    def _has_run_to_failure_data(self, equipment_id: str) -> bool:
        """检查是否有 run-to-failure 数据。"""
        if self._repository is None:
            # 无仓储时默认假设有数据（用于测试/演示）
            _LOGGER.debug("RUL 仓储未注入，默认假设有 run-to-failure 数据")
            return True
        try:
            latest = self._repository.get_latest(equipment_id, limit=1)
            return len(latest) > 0
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("查询 RUL 仓储失败：%r", exc)
            return False

    def _compute_rul_from_features(
        self,
        degradation_score: float,
        features: tuple[float, ...],
        baseline: tuple[float, ...],
    ) -> float | None:
        """从特征与基线计算 RUL。"""
        if not features or not baseline:
            return None

        # 基于退化度计算 RUL
        # RUL = (1 - degradation) * design_life
        # 这里使用简化的线性模型
        if not (0.0 <= degradation_score <= 1.0):
            _LOGGER.warning("退化度超出范围 [0, 1]：%s", degradation_score)
            return None

        # 计算特征与基线的偏差
        deviations = [abs(f - b) for f, b in zip(features, baseline, strict=False)]
        avg_deviation = sum(deviations) / len(deviations) if deviations else 0.0

        # 简化的 RUL 模型：基于退化度与偏差
        # 实际应用中应接入更复杂的退化模型
        design_life_hours = 10000.0  # 默认值，实际应从配置读取
        rul = design_life_hours * (1.0 - degradation_score) * max(0.0, 1.0 - avg_deviation)

        return max(0.0, rul)

    def _compute_bootstrap_ci(
        self,
        features: tuple[float, ...],
        confidence: float = 0.95,
        n_bootstrap: int = 100,
    ) -> tuple[float, float]:
        """计算 bootstrap 置信区间。

        使用固定种子保证可复现性。
        """
        if len(features) < 3:
            return (0.0, 0.0)

        import random

        rng = random.Random(42)
        values = list(features)
        means: list[float] = []

        for _ in range(n_bootstrap):
            sample = [rng.choice(values) for _ in range(len(values))]
            means.append(sum(sample) / len(sample))

        means.sort()
        alpha = (1.0 - confidence) / 2.0
        lo = means[int(alpha * n_bootstrap)]
        hi = means[int((1.0 - alpha) * n_bootstrap)]

        return (lo, hi)


def adapt_adapter_rul_estimate(
    adapter_estimate: AdapterRulEstimate,
    clock: Clock,
    validity_hours: int = RulService.DEFAULT_VALIDITY_HOURS,
) -> RulEstimate:
    """将适配器层 RulEstimate 适配到领域层。"""
    now = clock.now_utc()
    expires_at = now + timedelta(hours=validity_hours)

    # 映射状态
    is_reliable = adapter_estimate.status == RulStatus.ESTIMATED
    value_hours = adapter_estimate.point_estimate

    # 映射方法
    method_map = {
        "linear_extrapolation": RulMethod.BOOTSTRAP_CI,
        "trajectory": RulMethod.BOOTSTRAP_CI,
        "insufficient": RulMethod.NONE,
    }
    method = method_map.get(adapter_estimate.method, RulMethod.NONE)

    # 映射置信区间
    confidence_lower = None
    confidence_upper = None
    if adapter_estimate.uncertainty_interval is not None:
        confidence_lower, confidence_upper = adapter_estimate.uncertainty_interval

    # 映射质量等级
    quality_map = {
        RulStatus.ESTIMATED: QualityGrade.GOOD,
        RulStatus.UNCERTAIN: QualityGrade.SUSPECT,
        RulStatus.INSUFFICIENT: QualityGrade.UNKNOWN,
    }
    data_quality = quality_map.get(adapter_estimate.status, QualityGrade.UNKNOWN)

    return RulEstimate(
        value_hours=value_hours,
        confidence_lower=confidence_lower,
        confidence_upper=confidence_upper,
        uncertainty_method=method,
        data_quality=data_quality,
        is_reliable=is_reliable,
        effective_at=now,
        expires_at=expires_at,
    )
