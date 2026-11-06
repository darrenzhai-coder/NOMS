"""RUL 预测器适配器（F-RUL-01、TBD-18）。

RUL 点估计 + 区间 + 不可估计降级。
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from nom.domain.dataset import RulLabel
from nom.domain.run_to_failure import RunToFailureResult
from nom.ports.clock import Clock

__all__ = [
    "RulStatus",
    "RulEstimate",
    "estimate_rul",
    "estimate_rul_from_trajectory",
    "RulRepository",
]


# ---------------------------------------------------------------------------
# 枚举：RUL 三态
# ---------------------------------------------------------------------------

class RulStatus(StrEnum):
    """RUL 状态三态。"""

    ESTIMATED = "estimated"
    UNCERTAIN = "uncertain"
    INSUFFICIENT = "insufficient"


# ---------------------------------------------------------------------------
# 值对象：RUL 估计
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class RulEstimate:
    """RUL 估计（不可变）。"""

    point_estimate: float | None  # 小时
    lower_bound: float | None  # 小时
    upper_bound: float | None  # 小时
    status: RulStatus
    confidence: float
    degradation: float | None = None
    method: str = "insufficient"

    def is_estimated(self) -> bool:
        return self.status == RulStatus.ESTIMATED

    def is_uncertain(self) -> bool:
        return self.status == RulStatus.UNCERTAIN

    def is_insufficient(self) -> bool:
        return self.status == RulStatus.INSUFFICIENT

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "point_estimate": self.point_estimate,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "status": self.status.value,
            "confidence": self.confidence,
            "degradation": self.degradation,
            "method": self.method,
        }


# ---------------------------------------------------------------------------
# 趋势拟合（最小二乘法）
# ---------------------------------------------------------------------------

def _linear_fit(values: list[float]) -> tuple[float, float, float]:
    """线性回归，返回 (slope, intercept, r2)。"""
    n = len(values)
    if n < 2:
        return (0.0, values[0] if values else 0.0, 0.0)
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    numerator = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    denominator = sum((i - x_mean) ** 2 for i in range(n))
    if denominator == 0:
        return (0.0, y_mean, 0.0)
    slope = numerator / denominator
    intercept = y_mean - slope * x_mean
    # R²
    ss_res = sum((v - (slope * i + intercept)) ** 2 for i, v in enumerate(values))
    ss_tot = sum((v - y_mean) ** 2 for v in values)
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return (slope, intercept, r2)


def _bootstrap_ci(
    values: list[float], n_bootstrap: int = 100, seed: int = 42
) -> tuple[float, float]:
    """Bootstrap 重采样计算置信区间。"""
    if len(values) < 3:
        return (0.0, 0.0)
    rng = random.Random(seed)
    slopes = []
    for _ in range(n_bootstrap):
        sample = [rng.choice(values) for _ in range(len(values))]
        slope, _, _ = _linear_fit(sample)
        slopes.append(slope)
    slopes.sort()
    lo = slopes[int(n_bootstrap * 0.05)]
    hi = slopes[int(n_bootstrap * 0.95)]
    return (lo, hi)


# ---------------------------------------------------------------------------
# RUL 预测函数
# ---------------------------------------------------------------------------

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
    """
    if len(health_scores) < 3 or design_life_hours <= 0:
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.INSUFFICIENT,
            confidence=0.0,
            method="insufficient",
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
        )

    # 线性拟合
    slope, intercept, r2 = _linear_fit(valid_scores)

    if slope >= 0:
        # 健康分上升或稳定，无法预测失效
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.UNCERTAIN,
            confidence=r2,
            method=method,
        )

    # 外推到 health_score = 0 的时间点
    # score = slope * t + intercept = 0
    # t = -intercept / slope
    if slope == 0:
        return RulEstimate(
            point_estimate=None,
            lower_bound=None,
            upper_bound=None,
            status=RulStatus.UNCERTAIN,
            confidence=r2,
            method=method,
        )

    t_to_failure = -intercept / slope  # 索引单位
    # 转换为小时
    if len(timestamps) >= 2:
        time_span = (timestamps[-1] - timestamps[0]).total_seconds() / 3600.0
        if time_span > 0:
            hours_per_index = time_span / (len(timestamps) - 1)
            rul_hours = t_to_failure * hours_per_index
        else:
            rul_hours = t_to_failure * 24.0  # 默认 24 小时/索引
    else:
        rul_hours = t_to_failure * 24.0

    # Bootstrap 置信区间
    slope_lo, slope_hi = _bootstrap_ci(valid_scores)
    if slope_lo < 0 and slope_hi < 0:
        rul_lo = -intercept / slope_hi  # 更陡 → 更短 RUL
        rul_hi = -intercept / slope_lo  # 更平缓 → 更长 RUL
        if len(timestamps) >= 2:
            rul_lo *= hours_per_index
            rul_hi *= hours_per_index
    else:
        rul_lo = rul_hours * 0.5
        rul_hi = rul_hours * 1.5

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
    )


# ---------------------------------------------------------------------------
# RUL 仓储
# ---------------------------------------------------------------------------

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

    def get_latest(
        self, eq_id: str, limit: int = 10
    ) -> tuple[tuple[datetime, RulEstimate], ...]:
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