"""领域层：性能基准与容量实测（F-SYS-13、GB/T 46129—2025 7.4.2.7/9.1.3）。

承接冷启动、API 响应、DB 吞吐实测与阈值冻结。
D8 性能阈值未冻结时使用 status=pending_threshold，不得自拟阈值。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

__all__ = ["PerformanceStatus", "PerformanceBaseline"]


class PerformanceStatus(StrEnum):
    """性能基准状态。"""

    MEASURED = "measured"  # 已测量，阈值未冻结
    PENDING_THRESHOLD = "pending_threshold"  # 阈值待冻结（D8 未拍板）
    FROZEN = "frozen"  # 阈值已冻结
    EXCEEDED = "exceeded"  # 已超出阈值


@dataclass(frozen=True, slots=True)
class PerformanceBaseline:
    """性能基准值对象（不可变）。

    字段说明：
    - metric: 指标名称（如 stage_ms、api_p99_ms、db_write_tps）
    - baseline_value: 基准实测值
    - unit: 单位（ms、tps、ops/s 等）
    - threshold_warning: 告警阈值（可 None，冻结后才有值）
    - threshold_critical: 严重阈值（可 None，冻结后才有值）
    - measured_at: 测量时间
    - status: 当前状态
    """

    metric: str
    baseline_value: float
    unit: str
    threshold_warning: float | None
    threshold_critical: float | None
    measured_at: datetime
    status: PerformanceStatus

    def is_threshold_defined(self) -> bool:
        """阈值是否已定义。"""
        return self.threshold_warning is not None and self.threshold_critical is not None

    def check_exceeded(self, current_value: float) -> bool:
        """检查当前值是否超出严重阈值。"""
        if self.threshold_critical is None:
            return False
        return current_value > self.threshold_critical

    def check_warning(self, current_value: float) -> bool:
        """检查当前值是否超出告警阈值。"""
        if self.threshold_warning is None:
            return False
        return current_value > self.threshold_warning
