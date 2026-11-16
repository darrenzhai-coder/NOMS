"""预警领域实体与值对象（F-WARN-02，承接 GB/T 46129 6.3.5）。

包含：
- WarningStatus 枚举（定义在 ``warning_state``，此处再导出保持兼容）
- WarningRecord dataclass（不可变）
- 状态转换校验（委托 ``warning_state`` 的显式状态机）
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from nom.domain.warning_state import (
    WarningStatus,
    allowed_targets,
    can_transition,
    ensure_transition,
)
from nom.ports.clock import Clock

__all__ = [
    "WarningStatus",
    "WarningRecord",
]


@dataclass(frozen=True, slots=True)
class WarningRecord:
    """预警记录（不可变实体，F-WARN-02）。

    承接 GB/T 46129 6.3.5 条款：预警定期汇总/分类管理/评估反馈。
    所有时间字段为 UTC 时区。
    """

    id: str
    equipment_id: str
    sensor_id: str
    type: str  # 预警类型：rule_trigger / diagnosis_linked / quality_gate / manual
    severity: str  # 严重性：critical / major / minor / info
    message: str  # 预警消息
    status: WarningStatus = WarningStatus.ACTIVE
    created_at: datetime | None = None
    acknowledged_at: datetime | None = None
    acknowledged_by: str | None = None
    feedback: str | None = None  # 评估反馈内容
    feedback_at: datetime | None = None  # 评估反馈时间
    feedback_by: str | None = None  # 评估反馈人

    def acknowledge(self, by: str, clock: Clock) -> WarningRecord:
        """确认预警。

        参数:
            by: 操作人标识
            clock: 时钟端口（C-ARCH-04）

        返回:
            新的 WarningRecord 实例（status=ACKNOWLEDGED）

        抛出:
            InvalidWarningTransitionError: 状态转换不允许（ValueError 子类）
        """
        self._ensure_transition(WarningStatus.ACKNOWLEDGED)
        now = clock.now_utc()
        return replace(
            self,
            status=WarningStatus.ACKNOWLEDGED,
            acknowledged_at=now,
            acknowledged_by=by,
        )

    def silence(self, clock: Clock) -> WarningRecord:
        """静默预警。

        参数:
            clock: 时钟端口（C-ARCH-04）

        返回:
            新的 WarningRecord 实例（status=SILENCED）

        抛出:
            InvalidWarningTransitionError: 状态转换不允许（ValueError 子类）
        """
        self._ensure_transition(WarningStatus.SILENCED)
        return replace(self, status=WarningStatus.SILENCED)

    def resolve(self, clock: Clock) -> WarningRecord:
        """解决预警。

        参数:
            clock: 时钟端口（C-ARCH-04）

        返回:
            新的 WarningRecord 实例（status=RESOLVED）

        抛出:
            InvalidWarningTransitionError: 状态转换不允许（ValueError 子类）
        """
        self._ensure_transition(WarningStatus.RESOLVED)
        return replace(self, status=WarningStatus.RESOLVED)

    def reactivate(self, clock: Clock) -> WarningRecord:
        """重新激活预警（RESOLVED → ACTIVE）。

        用于已解决的预警重新触发的场景。

        参数:
            clock: 时钟端口（C-ARCH-04）

        返回:
            新的 WarningRecord 实例（status=ACTIVE）

        抛出:
            InvalidWarningTransitionError: 状态转换不允许（ValueError 子类）
        """
        self._ensure_transition(WarningStatus.ACTIVE)
        return replace(self, status=WarningStatus.ACTIVE)

    def add_feedback(self, content: str, by: str, clock: Clock) -> WarningRecord:
        """添加评估反馈。

        参数:
            content: 反馈内容
            by: 反馈人标识
            clock: 时钟端口（C-ARCH-04）

        返回:
            新的 WarningRecord 实例（含 feedback/feedback_at/feedback_by）
        """
        return replace(
            self,
            feedback=content,
            feedback_at=clock.now_utc(),
            feedback_by=by,
        )

    def is_active(self) -> bool:
        """是否为活跃状态。"""
        return self.status == WarningStatus.ACTIVE

    def allowed_targets(self) -> frozenset[WarningStatus]:
        """当前状态允许迁移到的目标集合。"""
        return allowed_targets(self.status)

    def can_transition_to(self, target: WarningStatus) -> bool:
        """检查是否允许转换到目标状态。"""
        return can_transition(self.status, target)

    def _ensure_transition(self, target: WarningStatus) -> None:
        """校验状态转换；不允许时抛出 ``InvalidWarningTransitionError``。"""
        ensure_transition(self.status, target)
