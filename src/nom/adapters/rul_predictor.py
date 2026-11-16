"""RUL 预测器适配器（F-RUL-01、TBD-18）。

RUL 点估计 + 区间 + 不可估计降级。
"""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

from nom.adapters.rul_math import (
    _bootstrap_ci,
    _compute_prediction_interval,
    _compute_residual_std,
    _compute_residuals,
    _compute_uncertainty_interval,
    _linear_fit,
    evaluate_effectiveness,
)
from nom.adapters.rul_types import RulEstimate, RulStatus
from nom.domain.run_to_failure import RunToFailureResult
from nom.ports.clock import Clock

__all__ = [
    "RulStatus",
    "RulEstimate",
    "estimate_rul",
    "estimate_rul_from_trajectory",
    "evaluate_effectiveness",
    "RulRepository",
]


def estimate_rul(
    health_scores: tuple[float, ...],
    timestamps: tuple[datetime, ...],
    design_life_hours: int,
    method: str = "linear_extrapolation",
    confidence: float = 0.95,
) -> RulEstimate:
    """预测 RUL。

    - 样本量 < 3：返回 INSUFFICIENT（AC-RUL-01）
    - linear_extrapolation：用最小二乘法拟合健康分趋势，外推到健康分=0
    - confidence：趋势 R²（拟合优度）
    - 不确定度量化：Bootstrap 置信区间 + 残差标准差 + 预测区间
    """
    if len(health_scores) < 3 or design_life_hours <= 0:
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.INSUFFICIENT,
            confidence=0.0,
            method="insufficient",
            uncertainty_interval=None,
            confidence_level=confidence,
            prediction_interval=None,
            residual_std=None,
            effective_samples=0,
        )

    # 过滤 NaN/inf
    valid_scores = [s for s in health_scores if not (math.isnan(s) or math.isinf(s))]
    if len(valid_scores) < 3:
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.INSUFFICIENT,
            confidence=0.0,
            method="insufficient",
            uncertainty_interval=None,
            confidence_level=confidence,
            prediction_interval=None,
            residual_std=None,
            effective_samples=0,
        )

    # 线性拟合
    slope, intercept, r2 = _linear_fit(valid_scores)
    n = len(valid_scores)

    if slope >= 0:
        # 健康分上升或稳定，无法预测失效
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.UNCERTAIN,
            confidence=r2,
            method=method,
            uncertainty_interval=None,
            confidence_level=confidence,
            prediction_interval=None,
            residual_std=None,
            effective_samples=n,
        )

    # 外推到 health_score = 0 的时间点
    if slope == 0:
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.UNCERTAIN,
            confidence=r2,
            method=method,
            uncertainty_interval=None,
            confidence_level=confidence,
            prediction_interval=None,
            residual_std=None,
            effective_samples=n,
        )

    t_to_failure = -intercept / slope  # 索引单位
    # 转换为小时
    hours_per_index = 24.0
    if len(timestamps) >= 2:
        time_span = (timestamps[-1] - timestamps[0]).total_seconds() / 3600.0
        if time_span > 0:
            hours_per_index = time_span / (len(timestamps) - 1)
    rul_hours = t_to_failure * hours_per_index

    # 残差分析
    residuals = _compute_residuals(valid_scores, slope, intercept)
    residual_std = _compute_residual_std(residuals)

    # Bootstrap 置信区间
    slope_lo, slope_hi = _bootstrap_ci(valid_scores)
    uncertainty_interval = _compute_uncertainty_interval(
        rul_hours, slope_lo, slope_hi, intercept, hours_per_index
    )
    rul_lo, rul_hi = uncertainty_interval

    # 预测区间（含残差不确定性）
    prediction_interval = _compute_prediction_interval(
        rul_hours, residual_std, hours_per_index, confidence
    )

    rul_hours = max(0.0, rul_hours)
    rul_lo = max(0.0, rul_lo)
    rul_hi = max(rul_lo, rul_hi)

    return RulEstimate(
        point_estimate=rul_hours,
        lower_bound=rul_lo,
        upper_bound=rul_hi,
        status=RulStatus.ESTIMATED,
        confidence=r2,
        method=method,
        uncertainty_interval=uncertainty_interval,
        confidence_level=confidence,
        prediction_interval=prediction_interval,
        residual_std=residual_std,
        effective_samples=n,
    )


def estimate_rul_from_trajectory(
    trajectory: RunToFailureResult,
    current_t: float,
) -> RulEstimate:
    """从全寿命轨迹推导 RUL（用于仿真验证）。

    - trajectory.failure_time_hours is None：返回 UNCERTAIN
    - point_estimate = failure_time_hours - current_t
    - lower_bound = point_estimate * 0.8、upper_bound = point_estimate * 1.2
    """
    if trajectory.failure_time_hours is None:
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.UNCERTAIN,
            confidence=0.5,
            method="trajectory",
            uncertainty_interval=None,
            confidence_level=0.95,
            prediction_interval=None,
            residual_std=None,
            effective_samples=len(trajectory.points),
        )

    rul = trajectory.failure_time_hours - current_t
    if rul < 0:
        rul = 0.0

    return RulEstimate(
        point_estimate=rul,
        lower_bound=rul * 0.8,
        upper_bound=rul * 1.2,
        status=RulStatus.ESTIMATED,
        confidence=0.9,
        method="trajectory",
        uncertainty_interval=(rul * 0.8, rul * 1.2),
        confidence_level=0.95,
        prediction_interval=(rul * 0.7, rul * 1.3),
        residual_std=rul * 0.1,
        effective_samples=len(trajectory.points),
    )


class RulRepository:
    """RUL 仓储（写 ``diagnosis`` 表的 rul 字段）。

    写队列可选，不注入时直接写（同步测试模式）。
    """

    __slots__ = ("_db_path", "_clock", "_write_queue")

    def __init__(
        self,
        db_path: Path,
        clock: Clock,
        write_queue=None,
    ) -> None:
        self._db_path = db_path
        self._clock = clock
        self._write_queue = write_queue

    def save(self, eq_id: str, rul: RulEstimate, observed_at: datetime) -> None:
        """UPDATE diagnosis 表。"""

        def _op(conn):
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE diagnosis
                SET rul_hours = ?, rul_lower = ?, rul_upper = ?,
                    rul_status = ?, rul_confidence = ?, rul_method = ?
                WHERE equipment_id = ? AND observed_at = ?
                """,
                (
                    rul.point_estimate,
                    rul.lower_bound,
                    rul.upper_bound,
                    rul.status.value,
                    rul.confidence,
                    rul.method,
                    eq_id,
                    observed_at.isoformat(),
                ),
            )

        if self._write_queue is not None:
            self._write_queue.submit(_op)
        else:
            import sqlite3

            conn = sqlite3.connect(self._db_path)
            try:
                _op(conn)
                conn.commit()
            finally:
                conn.close()

    def get_latest(self, eq_id: str, limit: int = 10) -> tuple[tuple[datetime, RulEstimate], ...]:
        """查询最新的 RUL 估计。"""
        import sqlite3

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT observed_at, rul_hours, rul_lower, rul_upper,
                       rul_status, rul_confidence, rul_method
                FROM diagnosis
                WHERE equipment_id = ? AND rul_hours IS NOT NULL
                ORDER BY observed_at DESC
                LIMIT ?
                """,
                (eq_id, limit),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                obs_str, point, lower, upper, status_str, conf, method = row
                results.append(
                    (
                        datetime.fromisoformat(obs_str),
                        RulEstimate(
                            point_estimate=point,
                            lower_bound=lower,
                            upper_bound=upper,
                            status=RulStatus(status_str),
                            confidence=conf,
                            method=method,
                        ),
                    )
                )
            return tuple(results)
        finally:
            conn.close()

    def get_predicted_devices(self) -> tuple[str, ...]:
        """查询当前 RUL 可估计的设备。"""
        import sqlite3

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT DISTINCT equipment_id
                FROM diagnosis d1
                WHERE rul_status = 'estimated'
                  AND observed_at = (
                      SELECT MAX(observed_at)
                      FROM diagnosis d2
                      WHERE d2.equipment_id = d1.equipment_id
                  )
                """
            )
            rows = cursor.fetchall()
            return tuple(row[0] for row in rows)
        finally:
            conn.close()
