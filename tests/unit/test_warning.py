"""预警领域单元测试（F-WARN-02）。

覆盖：
- WarningRecord 状态转换（acknowledge/silence/resolve）
- 状态转换校验
- 评估反馈
- 边界情况
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nom.domain.warning import WarningRecord, WarningStatus
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------


class FixedClock(Clock):
    """固定时钟，用于测试。"""

    def __init__(self, now: datetime) -> None:
        self._now = now

    def now_utc(self) -> datetime:
        return self._now


_NOW = datetime(2026, 11, 8, 12, 0, 0, tzinfo=UTC)
_CLOCK = FixedClock(_NOW)


def _make_warning(
    status: WarningStatus = WarningStatus.ACTIVE,
    **overrides,
) -> WarningRecord:
    defaults = {
        "id": "W001",
        "equipment_id": "EQ001",
        "sensor_id": "S001",
        "type": "rule_trigger",
        "severity": "major",
        "message": "测试预警",
        "created_at": _NOW,
    }
    defaults.update(overrides)
    return WarningRecord(status=status, **defaults)


# ---------------------------------------------------------------------------
# WarningStatus
# ---------------------------------------------------------------------------


class TestWarningStatus:
    def test_values(self) -> None:
        assert set(WarningStatus) == {
            WarningStatus.ACTIVE,
            WarningStatus.ACKNOWLEDGED,
            WarningStatus.SILENCED,
            WarningStatus.RESOLVED,
        }

    def test_str_enum(self) -> None:
        assert WarningStatus.ACTIVE == "active"
        assert WarningStatus.ACKNOWLEDGED == "acknowledged"


# ---------------------------------------------------------------------------
# WarningRecord 基础
# ---------------------------------------------------------------------------


class TestWarningRecordConstruction:
    def test_construction(self) -> None:
        w = _make_warning()
        assert w.id == "W001"
        assert w.equipment_id == "EQ001"
        assert w.sensor_id == "S001"
        assert w.type == "rule_trigger"
        assert w.severity == "major"
        assert w.message == "测试预警"
        assert w.status == WarningStatus.ACTIVE

    def test_default_status_is_active(self) -> None:
        w = _make_warning()
        assert w.status == WarningStatus.ACTIVE

    def test_is_active(self) -> None:
        w = _make_warning()
        assert w.is_active()

        w2 = _make_warning(status=WarningStatus.ACKNOWLEDGED)
        assert not w2.is_active()

    def test_frozen(self) -> None:
        w = _make_warning()
        with pytest.raises((AttributeError, TypeError)):
            w.status = WarningStatus.ACKNOWLEDGED


# ---------------------------------------------------------------------------
# 状态转换：acknowledge
# ---------------------------------------------------------------------------


class TestAcknowledge:
    def test_active_to_acknowledged(self) -> None:
        w = _make_warning(status=WarningStatus.ACTIVE)
        acked = w.acknowledge("operator1", _CLOCK)

        assert acked.status == WarningStatus.ACKNOWLEDGED
        assert acked.acknowledged_by == "operator1"
        assert acked.acknowledged_at == _NOW
        # 原实例不变
        assert w.status == WarningStatus.ACTIVE

    def test_acknowledged_to_acknowledged_raises(self) -> None:
        w = _make_warning(status=WarningStatus.ACKNOWLEDGED)
        with pytest.raises(ValueError, match=r"不允许从状态 acknowledged"):
            w.acknowledge("operator1", _CLOCK)

    def test_silenced_to_acknowledged_raises(self) -> None:
        w = _make_warning(status=WarningStatus.SILENCED)
        with pytest.raises(ValueError, match=r"不允许从状态 silenced"):
            w.acknowledge("operator1", _CLOCK)

    def test_resolved_to_acknowledged_raises(self) -> None:
        w = _make_warning(status=WarningStatus.RESOLVED)
        with pytest.raises(ValueError, match=r"不允许从状态 resolved"):
            w.acknowledge("operator1", _CLOCK)


# ---------------------------------------------------------------------------
# 状态转换：silence
# ---------------------------------------------------------------------------


class TestSilence:
    def test_active_to_silenced(self) -> None:
        w = _make_warning(status=WarningStatus.ACTIVE)
        silenced = w.silence(_CLOCK)

        assert silenced.status == WarningStatus.SILENCED
        assert w.status == WarningStatus.ACTIVE

    def test_acknowledged_to_silenced_raises(self) -> None:
        w = _make_warning(status=WarningStatus.ACKNOWLEDGED)
        with pytest.raises(ValueError, match=r"不允许从状态 acknowledged"):
            w.silence(_CLOCK)

    def test_resolved_to_silenced_raises(self) -> None:
        w = _make_warning(status=WarningStatus.RESOLVED)
        with pytest.raises(ValueError, match=r"不允许从状态 resolved"):
            w.silence(_CLOCK)


# ---------------------------------------------------------------------------
# 状态转换：resolve
# ---------------------------------------------------------------------------


class TestResolve:
    def test_active_to_resolved(self) -> None:
        w = _make_warning(status=WarningStatus.ACTIVE)
        resolved = w.resolve(_CLOCK)

        assert resolved.status == WarningStatus.RESOLVED
        assert w.status == WarningStatus.ACTIVE

    def test_acknowledged_to_resolved(self) -> None:
        w = _make_warning(status=WarningStatus.ACKNOWLEDGED)
        resolved = w.resolve(_CLOCK)

        assert resolved.status == WarningStatus.RESOLVED

    def test_silenced_to_resolved(self) -> None:
        w = _make_warning(status=WarningStatus.SILENCED)
        resolved = w.resolve(_CLOCK)

        assert resolved.status == WarningStatus.RESOLVED

    def test_resolved_to_resolved_raises(self) -> None:
        w = _make_warning(status=WarningStatus.RESOLVED)
        with pytest.raises(ValueError, match=r"不允许从状态 resolved"):
            w.resolve(_CLOCK)


# ---------------------------------------------------------------------------
# 状态转换：完整流程
# ---------------------------------------------------------------------------


class TestStateTransitionFlow:
    def test_full_flow_active_ack_resolved(self) -> None:
        """完整流程：ACTIVE → ACKNOWLEDGED → RESOLVED。"""
        w1 = _make_warning()
        assert w1.status == WarningStatus.ACTIVE

        w2 = w1.acknowledge("operator1", _CLOCK)
        assert w2.status == WarningStatus.ACKNOWLEDGED
        assert w2.acknowledged_by == "operator1"

        w3 = w2.resolve(_CLOCK)
        assert w3.status == WarningStatus.RESOLVED

    def test_active_to_resolved_direct(self) -> None:
        """直接解决：ACTIVE → RESOLVED。"""
        w1 = _make_warning()
        w2 = w1.resolve(_CLOCK)
        assert w2.status == WarningStatus.RESOLVED

    def test_active_silenced_resolved_flow(self) -> None:
        """静默后解决：ACTIVE → SILENCED → RESOLVED。"""
        w1 = _make_warning()
        w2 = w1.silence(_CLOCK)
        assert w2.status == WarningStatus.SILENCED

        # 静默后直接解决（SILENCED → RESOLVED）
        w3 = w2.resolve(_CLOCK)
        assert w3.status == WarningStatus.RESOLVED

    def test_resolved_to_active_flow(self) -> None:
        """重新触发：RESOLVED → ACTIVE。"""
        w1 = _make_warning(status=WarningStatus.RESOLVED)
        # RESOLVED → ACTIVE 通过 reactivate() 转换（重新激活）
        w2 = w1.reactivate(_CLOCK)
        assert w2.status == WarningStatus.ACTIVE


# ---------------------------------------------------------------------------
# 评估反馈
# ---------------------------------------------------------------------------


class TestFeedback:
    def test_add_feedback(self) -> None:
        w = _make_warning()
        updated = w.add_feedback("误报，实际为正常波动", "expert1", _CLOCK)

        assert updated.feedback == "误报，实际为正常波动"
        assert updated.feedback_by == "expert1"
        assert updated.feedback_at == _NOW
        # 原实例不变
        assert w.feedback is None

    def test_add_empty_feedback(self) -> None:
        w = _make_warning()
        updated = w.add_feedback("", "expert1", _CLOCK)
        # 空字符串允许，但应用层会校验
        assert updated.feedback == ""

    def test_feedback_on_acknowledged(self) -> None:
        w = _make_warning(status=WarningStatus.ACKNOWLEDGED)
        updated = w.add_feedback("确认为真实故障", "expert2", _CLOCK)
        assert updated.feedback == "确认为真实故障"

    def test_feedback_on_resolved(self) -> None:
        w = _make_warning(status=WarningStatus.RESOLVED)
        updated = w.add_feedback("已修复，更换轴承", "expert3", _CLOCK)
        assert updated.feedback == "已修复，更换轴承"


# ---------------------------------------------------------------------------
# can_transition_to
# ---------------------------------------------------------------------------


class TestCanTransitionTo:
    def test_active_allowed_transitions(self) -> None:
        w = _make_warning(status=WarningStatus.ACTIVE)
        assert w.can_transition_to(WarningStatus.ACKNOWLEDGED)
        assert w.can_transition_to(WarningStatus.SILENCED)
        assert w.can_transition_to(WarningStatus.RESOLVED)
        assert not w.can_transition_to(WarningStatus.ACTIVE)

    def test_acknowledged_allowed_transitions(self) -> None:
        w = _make_warning(status=WarningStatus.ACKNOWLEDGED)
        assert w.can_transition_to(WarningStatus.RESOLVED)
        assert w.can_transition_to(WarningStatus.ACTIVE)
        assert not w.can_transition_to(WarningStatus.ACKNOWLEDGED)
        assert not w.can_transition_to(WarningStatus.SILENCED)

    def test_silenced_allowed_transitions(self) -> None:
        w = _make_warning(status=WarningStatus.SILENCED)
        assert w.can_transition_to(WarningStatus.ACTIVE)
        assert w.can_transition_to(WarningStatus.RESOLVED)
        assert not w.can_transition_to(WarningStatus.ACKNOWLEDGED)

    def test_resolved_allowed_transitions(self) -> None:
        w = _make_warning(status=WarningStatus.RESOLVED)
        assert w.can_transition_to(WarningStatus.ACTIVE)
        assert not w.can_transition_to(WarningStatus.ACKNOWLEDGED)
        assert not w.can_transition_to(WarningStatus.SILENCED)
        assert not w.can_transition_to(WarningStatus.RESOLVED)


# ---------------------------------------------------------------------------
# 边界情况
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_none_timestamps(self) -> None:
        w = WarningRecord(
            id="W002",
            equipment_id="EQ002",
            sensor_id="S002",
            type="diagnosis_linked",
            severity="critical",
            message="严重预警",
            created_at=None,
        )
        assert w.created_at is None
        assert w.acknowledged_at is None
        assert w.acknowledged_by is None
        assert w.feedback is None
        assert w.feedback_at is None
        assert w.feedback_by is None

    def test_different_severities(self) -> None:
        for severity in ["critical", "major", "minor", "info"]:
            w = _make_warning(severity=severity)
            assert w.severity == severity

    def test_different_types(self) -> None:
        for wtype in ["rule_trigger", "diagnosis_linked", "quality_gate", "manual"]:
            w = _make_warning(type=wtype)
            assert w.type == wtype

    def test_long_message(self) -> None:
        long_msg = "x" * 1000
        w = _make_warning(message=long_msg)
        assert w.message == long_msg

    def test_unicode_message(self) -> None:
        w = _make_warning(message="泵轴承温度过高 ⚠️ 需要立即检查")
        assert "泵轴承" in w.message
