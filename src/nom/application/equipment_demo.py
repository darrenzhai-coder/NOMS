"""设备健康、遥测与质量演示数据（主文档 §6.3 契约接口）。

数据由 ``demo_data`` 的演示台账确定性派生：不访问数据库、不使用随机数，
当前时间由调用方通过 ``Clock`` 端口注入，保证测试可复现。

声明：非真实运行数据，仅用于系统功能演示与联调验证；结论均为演示口径，
不构成故障判定或运行操作指令。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from nom.application.demo_data import DEMO_TREND, demo_equipment_detail

__all__ = [
    "HealthSnapshot",
    "QualitySample",
    "TelemetrySample",
    "health_snapshot",
    "quality_series",
    "telemetry_series",
]

#: 单次响应最多返回的点数（契约要求 >500 截断）。
MAX_POINTS = 500
#: 遥测默认采样间隔。
_DEFAULT_STEP = timedelta(minutes=5)
_MIN_STEP_SECONDS = 300
#: 质量位取值（ADR-0007）。
_GRADE_GOOD = "good"
_GRADE_SUSPECT = "suspect"


@dataclass(frozen=True, slots=True)
class HealthSnapshot:
    """设备健康快照（三态 + 判据）。"""

    score: int
    level: str
    trend: float
    trend_direction: str
    confidence: float
    status: str
    computed_at: datetime


@dataclass(frozen=True, slots=True)
class TelemetrySample:
    """单个测点采样值。"""

    observed_at: datetime
    metric: str
    value: float
    quality: str
    unit: str


@dataclass(frozen=True, slots=True)
class QualitySample:
    """单个传感器的质量位记录。"""

    sensor_id: str
    observed_at: datetime
    grade: str
    reasons: tuple[str, ...]


def _level_from_score(score: int) -> str:
    """按健康分映射健康等级（与前端展示口径一致）。"""
    if score >= 85:
        return "HEALTHY"
    if score >= 70:
        return "DEGRADED"
    if score >= 60:
        return "AT_RISK"
    if score >= 40:
        return "CRITICAL"
    return "FAILED"


def _average_health() -> float:
    """全厂健康均值（取自演示趋势，避免两套口径）。"""
    if not DEMO_TREND:
        return 0.0
    return sum(float(item["avgHealth"]) for item in DEMO_TREND) / len(DEMO_TREND)


def health_snapshot(
    equipment_id: str,
    *,
    now: datetime,
    min_valid_sensors: int,
) -> HealthSnapshot | None:
    """返回设备健康快照；设备不存在返回 ``None``。"""
    detail = demo_equipment_detail(equipment_id)
    if detail is None:
        return None
    sensors = list(detail.get("sensors") or [])
    score = int(detail.get("healthScore", 0))
    level = str(detail.get("healthLabel") or _level_from_score(score))
    average = _average_health()
    trend = round(float(score) - average, 1)
    if trend > 0:
        direction = "up"
    elif trend < 0:
        direction = "down"
    else:
        direction = "unknown"
    count = len(sensors)
    confidence = round(min(0.95, 0.55 + 0.06 * count), 2) if count else 0.0
    if count < min_valid_sensors:
        status = "insufficient"
    elif confidence >= 0.75:
        status = "confirmed"
    else:
        status = "uncertain"
    return HealthSnapshot(
        score=score,
        level=level,
        trend=trend,
        trend_direction=direction,
        confidence=confidence,
        status=status,
        computed_at=now,
    )


def _select_sensors(sensors: list[dict], metrics: tuple[str, ...] | None) -> list[dict]:
    """按 ``metrics`` 过滤传感器；未指定时返回全部。"""
    if not metrics:
        return sensors
    wanted = set(metrics)
    return [sensor for sensor in sensors if str(sensor.get("name", "")) in wanted]


def _step(start: datetime, end: datetime, buckets: int) -> timedelta:
    """按时间跨度与最大点数计算采样间隔（最小 5 分钟）。"""
    span = (end - start).total_seconds()
    if span <= 0 or buckets <= 0:
        return _DEFAULT_STEP
    seconds = max(_MIN_STEP_SECONDS, int(math.ceil(span / buckets)))
    return timedelta(seconds=seconds)


def _sample_value(base: float, index: int, attention: bool) -> float:
    """确定性波形：基准值叠加小幅正弦漂移（不使用随机数）。"""
    ratio = 0.02 * math.sin(index / 5.0)
    offset = 0.015 if attention else 0.0
    return round(base * (1.0 + ratio + offset), 3)


def telemetry_series(
    equipment_id: str,
    *,
    start: datetime,
    end: datetime,
    metrics: tuple[str, ...] | None = None,
) -> tuple[TelemetrySample, ...] | None:
    """返回遥测序列；设备不存在返回 ``None``，时间区间倒置返回空元组。"""
    detail = demo_equipment_detail(equipment_id)
    if detail is None:
        return None
    if end <= start:
        return ()
    sensors = _select_sensors(list(detail.get("sensors") or []), metrics)
    if not sensors:
        return ()
    buckets = max(1, MAX_POINTS // len(sensors))
    step = _step(start, end, buckets)
    times: list[datetime] = []
    cursor = start
    while cursor <= end and len(times) < buckets:
        times.append(cursor)
        cursor += step
    samples: list[TelemetrySample] = []
    for index, observed_at in enumerate(times):
        for sensor in sensors:
            name = str(sensor.get("name", ""))
            base = float(sensor.get("value", 0.0) or 0.0)
            attention = str(sensor.get("status", "")) == "关注"
            samples.append(
                TelemetrySample(
                    observed_at=observed_at,
                    metric=name,
                    value=_sample_value(base, index, attention),
                    quality=_GRADE_SUSPECT if attention and index % 7 == 0 else _GRADE_GOOD,
                    unit=str(sensor.get("unit", "")),
                )
            )
    return tuple(samples[:MAX_POINTS])


def quality_series(
    equipment_id: str,
    *,
    start: datetime,
    end: datetime,
) -> tuple[QualitySample, ...] | None:
    """返回传感器质量位记录；设备不存在返回 ``None``。"""
    detail = demo_equipment_detail(equipment_id)
    if detail is None:
        return None
    sensors = list(detail.get("sensors") or [])
    if not sensors:
        return ()
    if end <= start:
        return ()
    mid = start + (end - start) / 2
    observed = (start, mid, end)
    records: list[QualitySample] = []
    for index, sensor in enumerate(sensors, start=1):
        attention = str(sensor.get("status", "")) == "关注"
        for point_index, observed_at in enumerate(observed):
            suspect = attention and point_index == len(observed) - 1
            records.append(
                QualitySample(
                    sensor_id=f"{equipment_id}-S{index:02d}",
                    observed_at=observed_at,
                    grade=_GRADE_SUSPECT if suspect else _GRADE_GOOD,
                    reasons=("jump_rate_exceeded",) if suspect else ("range_ok",),
                )
            )
    return tuple(records[:MAX_POINTS])


def parse_iso_utc(value: str) -> datetime:
    """解析 ISO 8601 时间；无时区按 UTC 处理，非法值抛 ``ValueError``。"""
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed
