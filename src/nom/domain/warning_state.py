"""预警状态机（F-WARN-02，承接 GB/T 46129 6.3.3 / 6.3.5）。

纯领域逻辑：不做 I/O、不依赖框架、不读时钟，可独立单测。
状态以 ``ACTIVE`` 表示“待处理（pending）”，显式迁移表只允许：
- ACTIVE → ACKNOWLEDGED / SILENCED / RESOLVED
- ACKNOWLEDGED → RESOLVED / ACTIVE
- SILENCED → ACTIVE / RESOLVED
- RESOLVED → ACTIVE（重新触发）

重复确认、已解除再解除、未确认直接静默等非法迁移一律抛出
``InvalidWarningTransitionError``，由 API 层映射为 HTTP 409。
"""

from __future__ import annotations

from enum import StrEnum

__all__ = [
    "ALLOWED_TRANSITIONS",
    "InvalidWarningTransitionError",
    "WarningStateMachine",
    "WarningStatus",
    "allowed_targets",
    "can_transition",
    "ensure_transition",
]


class WarningStatus(StrEnum):
    """预警状态枚举。

    状态流转：
    - ACTIVE（待处理）→ ACKNOWLEDGED → RESOLVED
    - ACTIVE → SILENCED → ACTIVE（静默过期后可恢复）
    - ACTIVE → RESOLVED（直接解决）
    - RESOLVED → ACTIVE（重新触发）
    """

    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    SILENCED = "silenced"
    RESOLVED = "resolved"


#: 允许的状态转换映射：当前状态 → 可转换的目标状态（唯一真值源）。
ALLOWED_TRANSITIONS: dict[WarningStatus, frozenset[WarningStatus]] = {
    WarningStatus.ACTIVE: frozenset(
        {
            WarningStatus.ACKNOWLEDGED,
            WarningStatus.SILENCED,
            WarningStatus.RESOLVED,
        }
    ),
    WarningStatus.ACKNOWLEDGED: frozenset(
        {
            WarningStatus.RESOLVED,
            WarningStatus.ACTIVE,
        }
    ),
    WarningStatus.SILENCED: frozenset(
        {
            WarningStatus.ACTIVE,
            WarningStatus.RESOLVED,
        }
    ),
    WarningStatus.RESOLVED: frozenset({WarningStatus.ACTIVE}),
}


class InvalidWarningTransitionError(ValueError):
    """非法状态迁移（供 API 层映射为 HTTP 409 状态冲突）。"""

    def __init__(
        self,
        current: WarningStatus,
        target: WarningStatus,
        allowed: frozenset[WarningStatus] | None = None,
    ) -> None:
        self.current = current
        self.target = target
        self.allowed = allowed if allowed is not None else allowed_targets(current)
        allowed_str = ", ".join(s.value for s in sorted(self.allowed, key=lambda s: s.value))
        super().__init__(
            f"不允许从状态 {current.value} 转换到 {target.value}；允许的目标状态：{allowed_str}"
        )


def allowed_targets(status: WarningStatus) -> frozenset[WarningStatus]:
    """返回当前状态允许迁移到的目标状态集合。"""
    return ALLOWED_TRANSITIONS.get(status, frozenset())


def can_transition(current: WarningStatus, target: WarningStatus) -> bool:
    """判断 ``current`` 是否允许迁移到 ``target``。"""
    return target in allowed_targets(current)


def ensure_transition(current: WarningStatus, target: WarningStatus) -> None:
    """校验迁移；不合法时抛出 ``InvalidWarningTransitionError``。"""
    if not can_transition(current, target):
        raise InvalidWarningTransitionError(current, target)


class WarningStateMachine:
    """显式预警状态机（不可变思路：每次迁移返回新实例的状态值）。

    这是一个轻量值对象：持有当前状态，``transition_to`` 校验后返回目标状态。
    原始状态不变，便于在领域层做无副作用校验。
    """

    __slots__ = ("_status",)

    def __init__(self, status: WarningStatus = WarningStatus.ACTIVE) -> None:
        self._status = status

    @property
    def status(self) -> WarningStatus:
        """当前状态。"""
        return self._status

    def allowed_targets(self) -> frozenset[WarningStatus]:
        """当前状态允许迁移到的目标集合。"""
        return allowed_targets(self._status)

    def can_transition_to(self, target: WarningStatus) -> bool:
        """是否允许迁移到目标状态。"""
        return can_transition(self._status, target)

    def transition_to(self, target: WarningStatus) -> WarningStatus:
        """校验并返回目标状态；非法迁移抛 ``InvalidWarningTransitionError``。"""
        ensure_transition(self._status, target)
        return target
