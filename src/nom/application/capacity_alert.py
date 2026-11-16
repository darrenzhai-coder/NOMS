"""容量告警判定（ADR-0018 §4、GB/T 46129 7.4.2.7）。

只做纯计算：输入实际占用与上限，输出自检 detail。
容量告警不判失败，仅让趋势在 ``--check`` 输出中可见。
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["CAPACITY_WARN_RATIO", "CapacityAlert", "evaluate_capacity"]

CAPACITY_WARN_RATIO = 0.8


@dataclass(frozen=True, slots=True)
class CapacityAlert:
    """容量告警结果。"""

    usage_bytes: int
    limit_bytes: int | None
    ratio: float
    warning: bool
    detail: str


def evaluate_capacity(
    usage_bytes: int,
    limit_bytes: int | None,
    *,
    warn_ratio: float = CAPACITY_WARN_RATIO,
) -> CapacityAlert:
    """按占用比例给出告警文本；未配置上限时只报告占用。"""
    if usage_bytes < 0:
        raise ValueError(f"usage_bytes 不能为负：{usage_bytes}")
    if not 0 < warn_ratio <= 1:
        raise ValueError(f"warn_ratio 必须在 (0, 1]，当前值: {warn_ratio}")

    used_mib = usage_bytes / (1024.0 * 1024.0)
    if limit_bytes is None or limit_bytes <= 0:
        return CapacityAlert(
            usage_bytes=usage_bytes,
            limit_bytes=limit_bytes,
            ratio=0.0,
            warning=False,
            detail=f"数据目录占用 {used_mib:.1f} MiB（未配置上限）",
        )

    ratio = usage_bytes / limit_bytes
    limit_mib = limit_bytes / (1024.0 * 1024.0)
    if ratio >= 1.0:
        return CapacityAlert(
            usage_bytes=usage_bytes,
            limit_bytes=limit_bytes,
            ratio=ratio,
            warning=True,
            detail=f"数据目录占用 {used_mib:.1f} MiB / {limit_mib:.1f} MiB（已超上限）",
        )
    if ratio >= warn_ratio:
        return CapacityAlert(
            usage_bytes=usage_bytes,
            limit_bytes=limit_bytes,
            ratio=ratio,
            warning=True,
            detail=f"数据目录占用 {used_mib:.1f} MiB / {limit_mib:.1f} MiB（告警：{ratio:.1%}）",
        )
    return CapacityAlert(
        usage_bytes=usage_bytes,
        limit_bytes=limit_bytes,
        ratio=ratio,
        warning=False,
        detail=f"数据目录占用 {used_mib:.1f} MiB / {limit_mib:.1f} MiB（{ratio:.1%}）",
    )
