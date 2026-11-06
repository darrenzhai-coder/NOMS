"""规则引擎值对象的单元测试（F-WARN-01、C-DOM-03/04、C-DATA-02）。

覆盖：RuleCondition 构造/校验、Rule.is_satisfied、Rule 构造/校验/noop、
RuleSet 查询、RuleHit 不可变性。
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from nom.domain.fault import Severity
from nom.domain.rule import (
    Rule,
    RuleCondition,
    RuleHit,
    RuleSet,
    RuleWhen,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)


def _make_condition(
    metric: str = "temperature",
    when: RuleWhen = RuleWhen.ON_ABOVE,
    **overrides,
) -> RuleCondition:
    defaults = {"threshold": 80.0}
    defaults.update(overrides)
    return RuleCondition(metric=metric, when=when, **defaults)


def _make_rule(
    rule_id: str = "R001",
    **overrides,
) -> Rule:
    defaults = {
        "version": "1.0.0",
        "content_sha256": "a" * 64,
        "condition": _make_condition(),
        "fault_hint": "PUMP_BEARING_WEAR",
        "severity": Severity.MAJOR,
        "sustain_seconds": 60,
        "cooldown_seconds": 300,
        "enabled": True,
        "updated_at": _NOW,
    }
    # 如果 overrides 里有 when/threshold/range_min/range_max，构造新 condition
    when = overrides.pop("when", None)
    if when is not None:
        cond_overrides = {}
        for key in ("threshold", "range_min", "range_max"):
            if key in overrides:
                cond_overrides[key] = overrides.pop(key)
        defaults["condition"] = _make_condition(when=when, **cond_overrides)
    defaults.update(overrides)
    return Rule(id=rule_id, **defaults)


def _make_rule_set(*rules: Rule, version: str = "1.0.0") -> RuleSet:
    return RuleSet(version=version, generated_at=_NOW, rules=rules)


# ---------------------------------------------------------------------------
# RuleCondition
# ---------------------------------------------------------------------------

class TestRuleCondition:
    def test_on_above_construction(self) -> None:
        c = _make_condition()
        assert c.when == RuleWhen.ON_ABOVE
        assert c.metric == "temperature"
        assert c.threshold == 80.0

    def test_on_below(self) -> None:
        c = _make_condition(when=RuleWhen.ON_BELOW, threshold=10.0)
        assert c.when == RuleWhen.ON_BELOW

    def test_on_range_valid(self) -> None:
        c = _make_condition(
            when=RuleWhen.ON_RANGE,
            range_min=20.0,
            range_max=80.0,
        )
        assert c.when == RuleWhen.ON_RANGE

    def test_on_range_missing_bounds_fails(self) -> None:
        with pytest.raises(ValueError, match=r"range_min"):
            _make_condition(when=RuleWhen.ON_RANGE)

    def test_on_range_reversed_fails(self) -> None:
        with pytest.raises(ValueError, match=r"range_min.*<.*range_max"):
            _make_condition(
                when=RuleWhen.ON_RANGE,
                range_min=80.0,
                range_max=20.0,
            )

    def test_zero_window_seconds_fails(self) -> None:
        with pytest.raises(ValueError, match=r"window_seconds"):
            _make_condition(window_seconds=0)

    def test_negative_window_seconds_fails(self) -> None:
        with pytest.raises(ValueError, match=r"window_seconds"):
            _make_condition(window_seconds=-1)

    def test_none_window_seconds_ok(self) -> None:
        c = _make_condition(window_seconds=None)
        assert c.window_seconds is None


# ---------------------------------------------------------------------------
# Rule.is_satisfied
# ---------------------------------------------------------------------------

class TestRuleIsSatisfied:
    def test_on_above_satisfied(self) -> None:
        rule = _make_rule()
        assert rule.is_satisfied(85.0, window_duration_seconds=120) is True

    def test_on_above_not_satisfied(self) -> None:
        rule = _make_rule()
        assert rule.is_satisfied(75.0, window_duration_seconds=120) is False

    def test_on_below_satisfied(self) -> None:
        rule = _make_rule(when=RuleWhen.ON_BELOW, threshold=10.0)
        assert rule.is_satisfied(5.0, window_duration_seconds=120) is True

    def test_on_below_not_satisfied(self) -> None:
        rule = _make_rule(when=RuleWhen.ON_BELOW, threshold=10.0)
        assert rule.is_satisfied(15.0, window_duration_seconds=120) is False

    def test_on_range_inside(self) -> None:
        rule = _make_rule(
            when=RuleWhen.ON_RANGE,
            range_min=20.0,
            range_max=80.0,
        )
        assert rule.is_satisfied(50.0, window_duration_seconds=120) is True

    def test_on_range_outside(self) -> None:
        rule = _make_rule(
            when=RuleWhen.ON_RANGE,
            range_min=20.0,
            range_max=80.0,
        )
        assert rule.is_satisfied(90.0, window_duration_seconds=120) is False

    def test_window_insufficient_returns_false(self) -> None:
        rule = _make_rule(sustain_seconds=60)
        assert rule.is_satisfied(85.0, window_duration_seconds=30) is False

    def test_nan_value_returns_false(self) -> None:
        rule = _make_rule()
        assert rule.is_satisfied(float("nan"), window_duration_seconds=120) is False

    def test_window_equal_sustain_ok(self) -> None:
        rule = _make_rule(sustain_seconds=60)
        assert rule.is_satisfied(85.0, window_duration_seconds=60) is True

    def test_on_change_returns_false(self) -> None:
        rule = _make_rule(when=RuleWhen.ON_CHANGE)
        assert rule.is_satisfied(85.0, window_duration_seconds=120) is False


# ---------------------------------------------------------------------------
# Rule
# ---------------------------------------------------------------------------

class TestRule:
    def test_construction(self) -> None:
        rule = _make_rule()
        assert rule.id == "R001"
        assert rule.fault_hint == "PUMP_BEARING_WEAR"
        assert rule.severity == Severity.MAJOR
        assert rule.sustain_seconds == 60
        assert rule.cooldown_seconds == 300
        assert rule.enabled is True

    def test_sha256_not_hex_fails(self) -> None:
        with pytest.raises(ValueError, match=r"content_sha256"):
            _make_rule(content_sha256="xyz")

    def test_sha256_short_fails(self) -> None:
        with pytest.raises(ValueError, match=r"content_sha256"):
            _make_rule(content_sha256="a" * 63)

    def test_sha256_uppercase_fails(self) -> None:
        with pytest.raises(ValueError, match=r"content_sha256"):
            _make_rule(content_sha256="A" * 64)

    def test_empty_id_fails(self) -> None:
        with pytest.raises(ValueError, match=r"id"):
            _make_rule(rule_id="")

    def test_empty_version_fails(self) -> None:
        with pytest.raises(ValueError, match=r"version"):
            _make_rule(version="")

    def test_empty_fault_hint_fails(self) -> None:
        with pytest.raises(ValueError, match=r"fault_hint"):
            _make_rule(fault_hint="")

    def test_negative_sustain_fails(self) -> None:
        with pytest.raises(ValueError, match=r"sustain_seconds"):
            _make_rule(sustain_seconds=-1)

    def test_negative_cooldown_fails(self) -> None:
        with pytest.raises(ValueError, match=r"cooldown_seconds"):
            _make_rule(cooldown_seconds=-1)

    def test_frozen(self) -> None:
        rule = _make_rule()
        with pytest.raises((AttributeError, TypeError)):
            rule.id = "X"

    def test_noop(self) -> None:
        rule = Rule.noop()
        assert rule.enabled is False
        assert rule.id == "noop"
        assert rule.content_sha256 == "0" * 64
        assert rule.fault_hint == "_HOLD_NOOP"


# ---------------------------------------------------------------------------
# RuleSet
# ---------------------------------------------------------------------------

class TestRuleSet:
    def test_get_exists(self) -> None:
        rs = _make_rule_set(_make_rule("A"), _make_rule("B"))
        assert rs.get("A").id == "A"

    def test_get_missing(self) -> None:
        rs = _make_rule_set(_make_rule("A"))
        assert rs.get("MISSING") is None

    def test_filter_by_fault_hint(self) -> None:
        rs = _make_rule_set(
            _make_rule("A", fault_hint="X"),
            _make_rule("B", fault_hint="Y"),
            _make_rule("C", fault_hint="X"),
        )
        hits = rs.filter_by_fault_hint("X")
        assert {r.id for r in hits} == {"A", "C"}

    def test_enabled_rules(self) -> None:
        rs = _make_rule_set(
            _make_rule("A", enabled=True),
            _make_rule("B", enabled=False),
            _make_rule("C", enabled=True),
        )
        enabled = rs.enabled_rules()
        assert {r.id for r in enabled} == {"A", "C"}

    def test_all_ids(self) -> None:
        rs = _make_rule_set(_make_rule("A"), _make_rule("B"))
        assert set(rs.all_ids()) == {"A", "B"}

    def test_size(self) -> None:
        rs = _make_rule_set(_make_rule("A"), _make_rule("B"))
        assert rs.size() == 2

    def test_empty(self) -> None:
        rs = RuleSet.empty()
        assert rs.size() == 0
        assert rs.get("ANY") is None
        assert rs.version == "0.0.0-placeholder"


# ---------------------------------------------------------------------------
# RuleHit
# ---------------------------------------------------------------------------

class TestRuleHit:
    def test_construction(self) -> None:
        hit = RuleHit(
            rule_id="R001",
            rule_version="1.0.0",
            fault_hint="PUMP_BEARING_WEAR",
            severity=Severity.MAJOR,
            value=85.0,
            threshold=80.0,
            hit_at=_NOW,
        )
        assert hit.value == 85.0
        assert hit.threshold == 80.0

    def test_frozen(self) -> None:
        hit = RuleHit(
            rule_id="R001",
            rule_version="1.0.0",
            fault_hint="X",
            severity=Severity.INFO,
            value=0.0,
            threshold=0.0,
            hit_at=_NOW,
        )
        with pytest.raises((AttributeError, TypeError)):
            hit.value = 90.0