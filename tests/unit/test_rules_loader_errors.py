"""规则加载器：错误路径与 RuleSet 集成测试（F-SYS-01、C-DOM-03/05/09）。

从 ``test_rules_loader.py`` 拆出以满足单文件 ≤400 行红线。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom.adapters.rules_loader import RulesConfigError, load_rules

pytestmark = pytest.mark.unit


def _write_rules(tmp_path: Path, text: str) -> Path:
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    path = rules_dir / "test.yaml"
    path.write_text(text, encoding="utf-8")
    return rules_dir


class TestLoadRulesErrors:
    def test_unknown_top_key_rejected(self, tmp_path: Path) -> None:
        yaml = """
unknown:
  a: 1
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="未知键"):
            load_rules(rules_dir)

    def test_unknown_rule_key_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
      extra: "should fail"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="未知键"):
            load_rules(rules_dir)

    def test_unknown_condition_key_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
        extra: "fail"
      fault_hint: "F1"
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="未知键"):
            load_rules(rules_dir)

    def test_missing_id_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="id"):
            load_rules(rules_dir)

    def test_missing_fault_hint_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="fault_hint"):
            load_rules(rules_dir)

    def test_invalid_when_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "invalid"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="on_above.*on_below.*on_range"):
            load_rules(rules_dir)

    def test_invalid_severity_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "invalid"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="critical.*major.*minor.*info"):
            load_rules(rules_dir)

    def test_negative_sustain_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
      sustain_seconds: -1
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="sustain_seconds"):
            load_rules(rules_dir)

    def test_negative_cooldown_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
      cooldown_seconds: -1
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="cooldown_seconds"):
            load_rules(rules_dir)

    def test_invalid_updated_at_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
      updated_at: "not-a-date"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="ISO 8601"):
            load_rules(rules_dir)

    def test_on_range_missing_bounds_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_range"
      fault_hint: "F1"
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="range_min"):
            load_rules(rules_dir)

    def test_on_range_reversed_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_range"
        range_min: 80.0
        range_max: 20.0
      fault_hint: "F1"
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="range_min.*<.*range_max"):
            load_rules(rules_dir)

    def test_invalid_yaml_rejected(self, tmp_path: Path) -> None:
        rules_dir = _write_rules(tmp_path, "rules:\n  items: [not-a-map]")
        with pytest.raises(RulesConfigError, match="必须是映射"):
            load_rules(rules_dir)

    def test_rules_items_not_list_rejected(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items: "not-a-list"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="必须是列表"):
            load_rules(rules_dir)


class TestRuleSetIntegration:
    def test_filter_by_fault_hint(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
    - id: "R002"
      version: "1.0.0"
      condition:
        metric: "vib"
        when: "on_above"
        threshold: 4.0
      fault_hint: "F2"
      severity: "major"
    - id: "R003"
      version: "1.0.0"
      condition:
        metric: "press"
        when: "on_below"
        threshold: 10.0
      fault_hint: "F1"
      severity: "minor"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        f1_rules = rules.filter_by_fault_hint("F1")
        assert {r.id for r in f1_rules} == {"R001", "R003"}

    def test_enabled_rules_filter(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
      enabled: true
    - id: "R002"
      version: "1.0.0"
      condition:
        metric: "vib"
        when: "on_above"
        threshold: 4.0
      fault_hint: "F2"
      severity: "major"
      enabled: false
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        enabled = rules.enabled_rules()
        assert {r.id for r in enabled} == {"R001"}

    def test_is_satisfied_works(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temp"
        when: "on_above"
        threshold: 80.0
      fault_hint: "F1"
      severity: "major"
      sustain_seconds: 0
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.is_satisfied(85.0, window_duration_seconds=10.0) is True
        assert rule.is_satisfied(75.0, window_duration_seconds=10.0) is False
