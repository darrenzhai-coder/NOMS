"""预警显式状态机单元测试（F-WARN-02，GB/T 46129 6.3.3 / 6.3.5）。

纯领域测试：不碰 DB、不启服务、不加载模型。
"""

from __future__ import annotations

import pytest

from nom.domain.warning_state import (
    ALLOWED_TRANSITIONS,
    InvalidWarningTransitionError,
    WarningStateMachine,
    WarningStatus,
    allowed_targets,
    can_transition,
    ensure_transition,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 迁移表
# ---------------------------------------------------------------------------


class TestTransitionTable:
    def test_active_targets(self) -> None:
        assert allowed_targets(WarningStatus.ACTIVE) == {
            WarningStatus.ACKNOWLEDGED,
            WarningStatus.SILENCED,
            WarningStatus.RESOLVED,
        }

    def test_acknowledged_targets(self) -> None:
        assert allowed_targets(WarningStatus.ACKNOWLEDGED) == {
            WarningStatus.RESOLVED,
            WarningStatus.ACTIVE,
        }

    def test_silenced_targets(self) -> None:
        assert allowed_targets(WarningStatus.SILENCED) == {
            WarningStatus.ACTIVE,
            WarningStatus.RESOLVED,
        }

    def test_resolved_targets(self) -> None:
        assert allowed_targets(WarningStatus.RESOLVED) == {WarningStatus.ACTIVE}

    def test_all_statuses_have_entry(self) -> None:
        assert set(ALLOWED_TRANSITIONS) == set(WarningStatus)

    def test_non_self_transitions(self) -> None:
        for status in WarningStatus:
            assert status not in allowed_targets(status)


# ---------------------------------------------------------------------------
# 合法迁移
# ---------------------------------------------------------------------------


class TestLegalTransitions:
    @pytest.mark.parametrize(
        ("current", "target"),
        [
            (WarningStatus.ACTIVE, WarningStatus.ACKNOWLEDGED),
            (WarningStatus.ACTIVE, WarningStatus.SILENCED),
            (WarningStatus.ACTIVE, WarningStatus.RESOLVED),
            (WarningStatus.ACKNOWLEDGED, WarningStatus.RESOLVED),
            (WarningStatus.ACKNOWLEDGED, WarningStatus.ACTIVE),
            (WarningStatus.SILENCED, WarningStatus.ACTIVE),
            (WarningStatus.SILENCED, WarningStatus.RESOLVED),
            (WarningStatus.RESOLVED, WarningStatus.ACTIVE),
        ],
    )
    def test_can_transition(self, current: WarningStatus, target: WarningStatus) -> None:
        assert can_transition(current, target) is True
        ensure_transition(current, target)  # 不抛异常
        machine = WarningStateMachine(current)
        assert machine.transition_to(target) == target

    def test_pending_to_acknowledged_to_resolved(self) -> None:
        """主流程：待处理 → 已确认 → 已解决。"""
        machine = WarningStateMachine()
        machine = WarningStateMachine(machine.transition_to(WarningStatus.ACKNOWLEDGED))
        machine = WarningStateMachine(machine.transition_to(WarningStatus.RESOLVED))
        assert machine.status == WarningStatus.RESOLVED

    def test_acknowledged_to_resolved(self) -> None:
        assert can_transition(WarningStatus.ACKNOWLEDGED, WarningStatus.RESOLVED)


# ---------------------------------------------------------------------------
# 非法迁移
# ---------------------------------------------------------------------------


class TestIllegalTransitions:
    @pytest.mark.parametrize(
        ("current", "target"),
        [
            (WarningStatus.ACKNOWLEDGED, WarningStatus.ACKNOWLEDGED),  # 重复确认
            (WarningStatus.RESOLVED, WarningStatus.RESOLVED),  # 已解除再解除
            (WarningStatus.RESOLVED, WarningStatus.ACKNOWLEDGED),
            (WarningStatus.RESOLVED, WarningStatus.SILENCED),
            (WarningStatus.ACKNOWLEDGED, WarningStatus.SILENCED),
            (WarningStatus.SILENCED, WarningStatus.ACKNOWLEDGED),
            (WarningStatus.ACTIVE, WarningStatus.ACTIVE),
        ],
    )
    def test_illegal_transition_raises(self, current: WarningStatus, target: WarningStatus) -> None:
        assert can_transition(current, target) is False
        with pytest.raises(InvalidWarningTransitionError):
            ensure_transition(current, target)

    def test_invalid_transition_is_value_error(self) -> None:
        with pytest.raises(ValueError):
            ensure_transition(WarningStatus.ACKNOWLEDGED, WarningStatus.ACKNOWLEDGED)

    def test_exception_carries_states_and_allowed(self) -> None:
        with pytest.raises(InvalidWarningTransitionError) as exc_info:
            ensure_transition(WarningStatus.RESOLVED, WarningStatus.RESOLVED)
        exc = exc_info.value
        assert exc.current == WarningStatus.RESOLVED
        assert exc.target == WarningStatus.RESOLVED
        assert exc.allowed == {WarningStatus.ACTIVE}
        assert "resolved" in str(exc)


# ---------------------------------------------------------------------------
# 状态机对象
# ---------------------------------------------------------------------------


class TestWarningStateMachine:
    def test_default_status_is_active(self) -> None:
        assert WarningStateMachine().status == WarningStatus.ACTIVE

    def test_explicit_status(self) -> None:
        machine = WarningStateMachine(WarningStatus.ACKNOWLEDGED)
        assert machine.status == WarningStatus.ACKNOWLEDGED

    def test_allowed_targets(self) -> None:
        machine = WarningStateMachine(WarningStatus.ACKNOWLEDGED)
        assert machine.allowed_targets() == {
            WarningStatus.RESOLVED,
            WarningStatus.ACTIVE,
        }

    def test_can_transition_to(self) -> None:
        machine = WarningStateMachine(WarningStatus.ACTIVE)
        assert machine.can_transition_to(WarningStatus.ACKNOWLEDGED)
        assert not machine.can_transition_to(WarningStatus.ACTIVE)

    def test_transition_does_not_mutate(self) -> None:
        machine = WarningStateMachine(WarningStatus.ACTIVE)
        result = machine.transition_to(WarningStatus.ACKNOWLEDGED)
        assert result == WarningStatus.ACKNOWLEDGED
        assert machine.status == WarningStatus.ACTIVE
