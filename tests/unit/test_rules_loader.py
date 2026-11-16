"""规则加载器的单元测试（F-SYS-01、C-DOM-03/05/09）。

覆盖：load_rules 正常/异常路径、RuleCondition 解析、Rule 解析、
RuleSet 合并、SHA-256 计算、重复 ID 检测、未知键拒绝。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nom.adapters.rules_loader import RulesConfigError, load_rules
from nom.domain.fault import Severity
from nom.domain.rule import RuleWhen

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)


def _write_rules(tmp_path: Path, text: str) -> Path:
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    path = rules_dir / "test.yaml"
    path.write_text(text, encoding="utf-8")
    return rules_dir


class TestLoadRules:
    def test_missing_dir_returns_empty(self, tmp_path: Path) -> None:
        rules = load_rules(tmp_path / "missing")
        assert rules.size() == 0
        assert rules.version == "0.0.0-empty"

    def test_empty_dir_returns_empty(self, tmp_path: Path) -> None:
        rules_dir = tmp_path / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        rules = load_rules(rules_dir)
        assert rules.size() == 0

    def test_single_rule(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "temperature"
        when: "on_above"
        threshold: 80.0
      fault_hint: "TEST_FAULT"
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        assert rules.size() == 1
        rule = rules.get("R001")
        assert rule is not None
        assert rule.id == "R001"
        assert rule.condition.metric == "temperature"
        assert rule.condition.when == RuleWhen.ON_ABOVE
        assert rule.condition.threshold == 80.0
        assert rule.fault_hint == "TEST_FAULT"
        assert rule.severity == Severity.MAJOR

    def test_multiple_rules(self, tmp_path: Path) -> None:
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
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        assert rules.size() == 2
        assert rules.get("R001") is not None
        assert rules.get("R002") is not None

    def test_multiple_files_merged(self, tmp_path: Path) -> None:
        rules_dir = tmp_path / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        (rules_dir / "a.yaml").write_text(
            """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "m1"
        when: "on_above"
        threshold: 1.0
      fault_hint: "F1"
      severity: "major"
""",
            encoding="utf-8",
        )
        (rules_dir / "b.yaml").write_text(
            """
rules:
  items:
    - id: "R002"
      version: "1.0.0"
      condition:
        metric: "m2"
        when: "on_above"
        threshold: 2.0
      fault_hint: "F2"
      severity: "major"
""",
            encoding="utf-8",
        )
        rules = load_rules(rules_dir)
        assert rules.size() == 2

    def test_on_below(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "pressure"
        when: "on_below"
        threshold: 10.0
      fault_hint: "F1"
      severity: "minor"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.condition.when == RuleWhen.ON_BELOW

    def test_on_range(self, tmp_path: Path) -> None:
        yaml = """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "current"
        when: "on_range"
        range_min: 10.0
        range_max: 50.0
      fault_hint: "F1"
      severity: "critical"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.condition.when == RuleWhen.ON_RANGE
        assert rule.condition.range_min == 10.0
        assert rule.condition.range_max == 50.0

    def test_sustain_cooldown(self, tmp_path: Path) -> None:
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
      sustain_seconds: 120
      cooldown_seconds: 600
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.sustain_seconds == 120
        assert rule.cooldown_seconds == 600

    def test_default_sustain_cooldown_zero(self, tmp_path: Path) -> None:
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
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.sustain_seconds == 0
        assert rule.cooldown_seconds == 0

    def test_enabled_default_true(self, tmp_path: Path) -> None:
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
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.enabled is True

    def test_enabled_false(self, tmp_path: Path) -> None:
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
      enabled: false
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.enabled is False

    def test_updated_at_parsed(self, tmp_path: Path) -> None:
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
      updated_at: "2026-11-07T12:00:00+08:00"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert rule.updated_at is not None
        assert rule.updated_at.tzinfo is not None

    def test_sha256_computed(self, tmp_path: Path) -> None:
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
"""
        rules_dir = _write_rules(tmp_path, yaml)
        rules = load_rules(rules_dir)
        rule = rules.get("R001")
        assert rule is not None
        assert len(rule.content_sha256) == 64
        assert rule.content_sha256.isalnum()

    def test_duplicate_id_rejected(self, tmp_path: Path) -> None:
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
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "vib"
        when: "on_above"
        threshold: 4.0
      fault_hint: "F2"
      severity: "major"
"""
        rules_dir = _write_rules(tmp_path, yaml)
        with pytest.raises(RulesConfigError, match="重复"):
            load_rules(rules_dir)

    def test_duplicate_id_across_files_rejected(self, tmp_path: Path) -> None:
        rules_dir = tmp_path / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        (rules_dir / "a.yaml").write_text(
            """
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
""",
            encoding="utf-8",
        )
        (rules_dir / "b.yaml").write_text(
            """
rules:
  items:
    - id: "R001"
      version: "1.0.0"
      condition:
        metric: "vib"
        when: "on_above"
        threshold: 4.0
      fault_hint: "F2"
      severity: "major"
""",
            encoding="utf-8",
        )
        with pytest.raises(RulesConfigError, match="重复"):
            load_rules(rules_dir)



