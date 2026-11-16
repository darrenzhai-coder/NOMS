"""分级数据保留策略（F-SYS-13 部分、ADR-0018、GB/T 46129 7.4.2.7）。

纯函数：只计算 cutoff 与做取值校验，不访问数据库、不删除任何文件。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

__all__ = [
    "ALL_TIERS",
    "DataTier",
    "RetentionCutoff",
    "RetentionPolicy",
    "build_cutoffs",
    "validate_retention_days",
]


class DataTier(StrEnum):
    """保留策略分级（与数据分类口径一致）。"""

    TIME_SERIES = "time_series"
    STRUCTURED = "structured"
    UNSTRUCTURED = "unstructured"
    AUDIT = "audit"

    @property
    def label(self) -> str:
        """中文名称。"""
        return _TIER_LABELS[self]


_TIER_LABELS: dict[DataTier, str] = {
    DataTier.TIME_SERIES: "时序数据",
    DataTier.STRUCTURED: "结构化数据",
    DataTier.UNSTRUCTURED: "非结构化数据",
    DataTier.AUDIT: "审计数据",
}

ALL_TIERS: tuple[DataTier, ...] = (
    DataTier.TIME_SERIES,
    DataTier.STRUCTURED,
    DataTier.UNSTRUCTURED,
    DataTier.AUDIT,
)


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    """分级保留期（单位：天；0 仅允许用于审计，表示永久）。"""

    time_series_days: int = 540
    structured_days: int = 540
    unstructured_days: int = 540
    audit_days: int = 0

    def __post_init__(self) -> None:
        for tier, days in self.as_map().items():
            if days < 0:
                raise ValueError(f"{tier.value} 保留天数不能为负：{days}")
            if tier is not DataTier.AUDIT and days == 0:
                raise ValueError(f"{tier.value} 保留天数必须 > 0")
            if tier is DataTier.AUDIT and days == 0:
                continue

    def as_map(self) -> dict[DataTier, int]:
        """返回 tier → days 映射。"""
        return {
            DataTier.TIME_SERIES: self.time_series_days,
            DataTier.STRUCTURED: self.structured_days,
            DataTier.UNSTRUCTURED: self.unstructured_days,
            DataTier.AUDIT: self.audit_days,
        }

    def days_for(self, tier: DataTier) -> int:
        """返回指定分级的保留天数。"""
        return self.as_map()[tier]


@dataclass(frozen=True, slots=True)
class RetentionCutoff:
    """某一分级本次清理的截止时间。"""

    tier: DataTier
    retention_days: int
    cutoff: datetime

    def to_dict(self) -> dict[str, object]:
        """序列化为 JSON 友好结构。"""
        return {
            "tier": self.tier.value,
            "label": self.tier.label,
            "retention_days": self.retention_days,
            "cutoff": self.cutoff.isoformat(),
        }


def build_cutoffs(policy: RetentionPolicy, now: datetime) -> tuple[RetentionCutoff, ...]:
    """按策略为每个分级计算 cutoff。

    ``now`` 必须为带时区时间；无时区输入视为非法（禁止隐式本地时区）。
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now 必须为带时区的 UTC 时间")
    now_utc = now.astimezone(UTC)
    cutoffs: list[RetentionCutoff] = []
    for tier in ALL_TIERS:
        days = policy.days_for(tier)
        if tier is DataTier.AUDIT and days == 0:
            # 永久保留：cutoff 取不早于纪元的时间，调用方据此不删除。
            cutoff = datetime(1970, 1, 1, tzinfo=UTC)
        else:
            cutoff = now_utc - timedelta(days=days)
        cutoffs.append(RetentionCutoff(tier=tier, retention_days=days, cutoff=cutoff))
    return tuple(cutoffs)


def validate_retention_days(retention_days: int, refueling_cycle_days: int) -> str | None:
    """启动校验：保留期不得低于换料周期折算值。

    返回错误说明；通过时返回 ``None``。
    """
    if retention_days <= 0:
        return f"data.retention_days 必须为正整数，当前值: {retention_days}"
    if refueling_cycle_days <= 0:
        return f"data.refueling_cycle_days 必须为正整数，当前值: {refueling_cycle_days}"
    if retention_days < refueling_cycle_days:
        return (
            "data.retention_days "
            f"({retention_days} 天) 低于换料周期折算值 "
            f"({refueling_cycle_days} 天)，拒绝启动"
        )
    return None
