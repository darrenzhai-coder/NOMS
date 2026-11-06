"""健康评分器适配器（F-HEAL-01/02、C-AI-09/10/11）。

健康评分与等级、退化趋势与变化率。
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from nom.domain.config_schema import HealthWeights
from nom.ports.clock import Clock

__all__ = [
    "HealthLevel",
    "HealthScore",
    "compute_health_score",
    "compute_trend",
    "HealthRepository",
]


# ---------------------------------------------------------------------------
# 枚举：健康等级
# ---------------------------------------------------------------------------

class HealthLevel(StrEnum):
    """健康等级。"""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    AT_RISK = "at_risk"
    CRITICAL = "critical"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# 值对象：健康评分
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class HealthScore:
    """健康评分（不可变）。"""

    score: float  # [0, 100]
    level: HealthLevel
    trend: float  # 退化趋势斜率
    trend_direction: str  # "improving" / "stable" / "declining"
    confidence: float
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not (0.0 <= self.score <= 100.0):
            raise ValueError("score 必须在 [0, 100] 范围内")
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence 必须在 [0, 1] 范围内")

    def is_degraded(self) -> bool:
        """是否已退化（非 HEALTHY）。"""
        return self.level in (
            HealthLevel.DEGRADED,
            HealthLevel.AT_RISK,
            HealthLevel.CRITICAL,
            HealthLevel.FAILED,
        )

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "score": self.score,
            "level": self.level.value,
            "trend": self.trend,
            "trend_direction": self.trend_direction,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
        }


# ---------------------------------------------------------------------------
# 趋势计算
# ---------------------------------------------------------------------------

def compute_trend(scores: tuple[float, ...]) -> tuple[float, str]:
    """计算趋势斜率与方向。

    样本量 < 2 返回 (0, "unknown")。
    用最小二乘法（纯 Python）。
    """
    n = len(scores)
    if n < 2:
        return (0.0, "unknown")

    x_mean = (n - 1) / 2.0
    y_mean = sum(scores) / n
    numerator = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(scores))
    denominator = sum((i - x_mean) ** 2 for i in range(n))
    if denominator == 0:
        return (0.0, "stable")
    slope = numerator / denominator

    if slope > 0.1:
        direction = "improving"
    elif slope < -0.1:
        direction = "declining"
    else:
        direction = "stable"

    return (slope, direction)


# ---------------------------------------------------------------------------
# 健康评分计算
# ---------------------------------------------------------------------------

def compute_health_score(
    anomaly_score: float,
    fault_prob: float,
    life_consumed: float,
    rul_ratio: float,
    weights: HealthWeights,
    history: tuple[float, ...] = (),
) -> HealthScore:
    """加权健康评分。

    Args:
        anomaly_score: 异常分数 [0, 1]
        fault_prob: 故障概率 [0, 1]
        life_consumed: 已消耗寿命比例 [0, 1]
        rul_ratio: RUL / design_life [0, 1]
        weights: 健康权重（权重之和 = 100）
        history: 历史健康分（用于趋势计算）

    Returns:
        HealthScore
    """
    # 校验输入
    for name, val in [
        ("anomaly_score", anomaly_score),
        ("fault_prob", fault_prob),
        ("life_consumed", life_consumed),
        ("rul_ratio", rul_ratio),
    ]:
        if math.isnan(val) or math.isinf(val):
            # 数据不足 → 返回 insufficient（AC-HEAL-02）
            return HealthScore(
                score=0.0,
                level=HealthLevel.FAILED,
                trend=0.0,
                trend_direction="unknown",
                confidence=0.0,
                evidence=("数据不足",),
            )

    # 归一化到 [0, 1]
    a = max(0.0, min(1.0, anomaly_score))
    f = max(0.0, min(1.0, fault_prob))
    l = max(0.0, min(1.0, life_consumed))
    r = max(0.0, min(1.0, rul_ratio))

    # 加权健康评分
    # score = 100 - (anomaly * w1 + fault_prob * w2 + life_consumed * w3 + (1 - rul_ratio) * w4) / 4 * 100
    weighted = (
        a * weights.anomaly
        + f * weights.fault_prob
        + l * weights.life_consumed
        + (1.0 - r) * weights.rul_low
    )
    score = 100.0 - weighted / 4.0
    score = max(0.0, min(100.0, score))

    # 等级判定
    if score >= 80.0:
        level = HealthLevel.HEALTHY
    elif score >= 60.0:
        level = HealthLevel.DEGRADED
    elif score >= 40.0:
        level = HealthLevel.AT_RISK
    elif score >= 20.0:
        level = HealthLevel.CRITICAL
    else:
        level = HealthLevel.FAILED

    # 趋势计算
    all_scores = history + (score,)
    trend, direction = compute_trend(all_scores)

    # 置信度：1 - anomaly_score（异常分数越高，健康评分越不确定）
    confidence = 1.0 - a

    return HealthScore(
        score=score,
        level=level,
        trend=trend,
        trend_direction=direction,
        confidence=confidence,
    )


# ---------------------------------------------------------------------------
# 健康仓储
# ---------------------------------------------------------------------------

class HealthRepository:
    """健康仓储（写 ``diagnosis`` 表的 health_score 字段）。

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

    def save(self, eq_id: str, score: HealthScore, observed_at: datetime) -> None:
        """UPDATE diagnosis 表。"""

        def _op(conn):
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE diagnosis
                SET health_score = ?, health_level = ?, health_trend = ?,
                    health_direction = ?, health_confidence = ?
                WHERE equipment_id = ? AND observed_at = ?
                """,
                (
                    score.score,
                    score.level.value,
                    score.trend,
                    score.trend_direction,
                    score.confidence,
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
    ) -> tuple[tuple[datetime, HealthScore], ...]:
        """查询最新的健康评分。"""
        import sqlite3

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT observed_at, health_score, health_level, health_trend,
                       health_direction, health_confidence
                FROM diagnosis
                WHERE equipment_id = ? AND health_score IS NOT NULL
                ORDER BY observed_at DESC
                LIMIT ?
                """,
                (eq_id, limit),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                obs_str, score_val, level_str, trend_val, direction, conf_val = row
                results.append(
                    (
                        datetime.fromisoformat(obs_str),
                        HealthScore(
                            score=score_val,
                            level=HealthLevel(level_str),
                            trend=trend_val,
                            trend_direction=direction,
                            confidence=conf_val,
                        ),
                    )
                )
            return tuple(results)
        finally:
            conn.close()

    def get_trend(
        self, eq_id: str, hours: int = 24 * 7
    ) -> tuple[tuple[datetime, HealthScore], ...]:
        """查询最近 N 小时的健康评分。"""
        import sqlite3
        from datetime import timedelta

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cutoff = (self._clock.now_utc() - timedelta(hours=hours)).isoformat()
            cursor.execute(
                """
                SELECT observed_at, health_score, health_level, health_trend,
                       health_direction, health_confidence
                FROM diagnosis
                WHERE equipment_id = ? AND observed_at >= ? AND health_score IS NOT NULL
                ORDER BY observed_at ASC
                """,
                (eq_id, cutoff),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                obs_str, score_val, level_str, trend_val, direction, conf_val = row
                results.append(
                    (
                        datetime.fromisoformat(obs_str),
                        HealthScore(
                            score=score_val,
                            level=HealthLevel(level_str),
                            trend=trend_val,
                            trend_direction=direction,
                            confidence=conf_val,
                        ),
                    )
                )
            return tuple(results)
        finally:
            conn.close()

    def get_degraded_devices(self) -> tuple[str, ...]:
        """查询当前健康分 < 60 的设备。"""
        import sqlite3

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            # 取每个设备最新的一条记录
            cursor.execute(
                """
                SELECT DISTINCT equipment_id
                FROM diagnosis d1
                WHERE health_score < 60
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