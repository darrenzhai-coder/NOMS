"""规则注册表单元测试（F-SYS-01、C-DOM-03/05/09）。

覆盖：RuleEntry dataclass、YamlRuleRegistry 加载/校验/版本/重载、缺失文件、
按类型查询、重复检测、未知键拒绝。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from nom.adapters.rule_registry import (
    RuleRegistryConfigError,
    YamlRuleRegistry,
    _content_sha256,
)
from nom.domain.rule_registry import RuleEntry, RuleType, RuleTypeError

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 测试辅助
# ---------------------------------------------------------------------------


def _write_yaml(tmp_path: Path, *lines: str) -> Path:
    """写入 YAML 文件并返回路径。"""
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    path = rules_dir / "test.yaml"
    path.write_text("\n".join(lines), encoding="utf-8")
    return rules_dir


def _write_rule_file(
    tmp_path: Path,
    rule_type: str,
    filename: str,
    *rules: dict[str, object],
) -> Path:
    """在指定子目录下写入规则文件。"""
    subdir = tmp_path / "rules" / rule_type
    subdir.mkdir(parents=True, exist_ok=True)
    path = subdir / filename
    content = {"rules": list(rules)}
    path.write_text(
        yaml.safe_dump(content, sort_keys=True, allow_unicode=True),
        encoding="utf-8",
    )
    return tmp_path / "rules"


def _make_rule(
    name: str = "test_rule",
    version: str = "1.0.0",
    enabled: bool = True,
    **content_extra: object,
) -> dict[str, object]:
    """构造一条规则字典。"""
    content: dict[str, object] = {
        "metric": "temperature",
        "threshold": 80.0,
    }
    content.update(content_extra)
    return {
        "name": name,
        "version": version,
        "enabled": enabled,
        "content": content,
    }


# ---------------------------------------------------------------------------
# RuleEntry 测试
# ---------------------------------------------------------------------------


class TestRuleEntry:
    """RuleEntry dataclass 测试。"""

    def test_valid_entry(self) -> None:
        """合法条目创建成功。"""
        entry = RuleEntry(
            name="test_rule",
            type=RuleType.CLEANING,
            version="1.0.0",
            content_sha256="a" * 64,
            loaded_at=datetime.now(UTC),
        )
        assert entry.name == "test_rule"
        assert entry.type == RuleType.CLEANING
        assert entry.version == "1.0.0"
        assert entry.content_sha256 == "a" * 64

    def test_empty_name_rejected(self) -> None:
        """空名称被拒绝。"""
        with pytest.raises(ValueError, match="名称"):
            RuleEntry(
                name="",
                type=RuleType.CLEANING,
                version="1.0.0",
                content_sha256="a" * 64,
                loaded_at=datetime.now(UTC),
            )

    def test_empty_version_rejected(self) -> None:
        """空版本被拒绝。"""
        with pytest.raises(ValueError, match="版本号"):
            RuleEntry(
                name="test",
                type=RuleType.CLEANING,
                version="",
                content_sha256="a" * 64,
                loaded_at=datetime.now(UTC),
            )

    def test_invalid_sha256_rejected(self) -> None:
        """无效 SHA256 被拒绝。"""
        with pytest.raises(ValueError, match="64 位"):
            RuleEntry(
                name="test",
                type=RuleType.CLEANING,
                version="1.0.0",
                content_sha256="short",
                loaded_at=datetime.now(UTC),
            )


# ---------------------------------------------------------------------------
# YamlRuleRegistry 测试
# ---------------------------------------------------------------------------


class TestYamlRuleRegistry:
    """YamlRuleRegistry 测试。"""

    def test_missing_dir_returns_empty(self, tmp_path: Path) -> None:
        """目录不存在返回空注册表。"""
        registry = YamlRuleRegistry(tmp_path / "missing")
        assert len(registry.get_rules()) == 0
        assert registry.version == "0.0.0-empty"

    def test_empty_dir_returns_empty(self, tmp_path: Path) -> None:
        """空目录返回空注册表。"""
        rules_dir = tmp_path / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        registry = YamlRuleRegistry(rules_dir)
        assert len(registry.get_rules()) == 0

    def test_single_cleaning_rule(self, tmp_path: Path) -> None:
        """单条清洗规则加载成功。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            _make_rule("vibration_filter", version="1.0.0"),
        )
        registry = YamlRuleRegistry(rules_dir)
        rules = registry.get_rules(RuleType.CLEANING)
        assert len(rules) == 1
        assert rules[0].name == "vibration_filter"
        assert rules[0].type == RuleType.CLEANING
        assert rules[0].version == "1.0.0"
        assert rules[0].enabled is True

    def test_multiple_types_separate_dirs(self, tmp_path: Path) -> None:
        """多类型规则按子目录分组加载。"""
        _write_rule_file(
            tmp_path,
            "cleaning",
            "cleaning.yaml",
            _make_rule("clean_rule", version="1.0.0"),
        )
        _write_rule_file(
            tmp_path,
            "diagnosis",
            "diagnosis.yaml",
            _make_rule("diag_rule", version="2.0.0"),
        )
        _write_rule_file(
            tmp_path,
            "warning",
            "warning.yaml",
            _make_rule("warn_rule", version="1.5.0"),
        )
        rules_dir = tmp_path / "rules"
        registry = YamlRuleRegistry(rules_dir)

        assert len(registry.get_rules(RuleType.CLEANING)) == 1
        assert len(registry.get_rules(RuleType.DIAGNOSIS)) == 1
        assert len(registry.get_rules(RuleType.WARNING)) == 1
        assert len(registry.get_rules()) == 3

    def test_get_rule_by_name_and_type(self, tmp_path: Path) -> None:
        """按名称和类型查询规则。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            _make_rule("rule_a", version="1.0.0"),
        )
        registry = YamlRuleRegistry(rules_dir)

        entry = registry.get_rule("rule_a", RuleType.CLEANING)
        assert entry is not None
        assert entry.name == "rule_a"

        assert registry.get_rule("nonexistent", RuleType.CLEANING) is None
        assert registry.get_rule("rule_a", RuleType.DIAGNOSIS) is None

    def test_reload(self, tmp_path: Path) -> None:
        """重载规则注册表。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            _make_rule("rule_v1", version="1.0.0"),
        )
        registry = YamlRuleRegistry(rules_dir)
        assert len(registry.get_rules(RuleType.CLEANING)) == 1

        # 添加新规则文件
        _write_rule_file(
            tmp_path,
            "cleaning",
            "new.yaml",
            _make_rule("rule_v2", version="2.0.0"),
        )
        registry.reload()
        assert len(registry.get_rules(RuleType.CLEANING)) == 2

    def test_validate_valid_entry(self, tmp_path: Path) -> None:
        """校验合法条目通过。"""
        registry = YamlRuleRegistry(tmp_path / "missing")
        entry = RuleEntry(
            name="test",
            type=RuleType.CLEANING,
            version="1.0.0",
            content_sha256="a" * 64,
            loaded_at=datetime.now(UTC),
        )
        issues = registry.validate(entry)
        assert len(issues) == 0

    def test_validate_invalid_sha256(self, tmp_path: Path) -> None:
        """校验非法 SHA256 失败（dataclass 已校验名称/版本，这里测试额外校验）。"""
        registry = YamlRuleRegistry(tmp_path / "missing")
        # 使用合法名称和版本，但非法 SHA256（非十六进制）
        entry = RuleEntry(
            name="test",
            type=RuleType.CLEANING,
            version="1.0.0",
            content_sha256="G" * 64,  # 非十六进制字符
            loaded_at=datetime.now(UTC),
        )
        issues = registry.validate(entry)
        assert any("十六进制" in i for i in issues)

    def test_duplicate_name_rejected(self, tmp_path: Path) -> None:
        """重复规则名称被拒绝。"""
        _write_rule_file(
            tmp_path,
            "cleaning",
            "a.yaml",
            _make_rule("dup", version="1.0.0"),
        )
        _write_rule_file(
            tmp_path,
            "cleaning",
            "b.yaml",
            _make_rule("dup", version="2.0.0"),
        )
        rules_dir = tmp_path / "rules"
        with pytest.raises(RuleRegistryConfigError, match="重复"):
            YamlRuleRegistry(rules_dir)

    def test_unknown_key_rejected(self, tmp_path: Path) -> None:
        """未知键被拒绝。"""
        rules_dir = tmp_path / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        subdir = rules_dir / "cleaning"
        subdir.mkdir(parents=True, exist_ok=True)
        path = subdir / "test.yaml"
        # 包含未知键的规则
        content = {
            "rules": [
                {
                    "name": "test",
                    "version": "1.0.0",
                    "enabled": True,
                    "content": {"metric": "temp"},
                    "extra_key": "should_fail",
                }
            ]
        }
        path.write_text(
            yaml.safe_dump(content, sort_keys=True, allow_unicode=True),
            encoding="utf-8",
        )
        with pytest.raises(RuleRegistryConfigError, match="未知键"):
            YamlRuleRegistry(rules_dir)

    def test_missing_name_rejected(self, tmp_path: Path) -> None:
        """缺少 name 被拒绝。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            {"version": "1.0.0", "content": {"metric": "temp"}},
        )
        with pytest.raises(RuleRegistryConfigError, match="name"):
            YamlRuleRegistry(rules_dir)

    def test_missing_content_rejected(self, tmp_path: Path) -> None:
        """缺少 content 被拒绝。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            {"name": "test", "version": "1.0.0"},
        )
        with pytest.raises(RuleRegistryConfigError, match="content"):
            YamlRuleRegistry(rules_dir)

    def test_content_sha256_computed(self, tmp_path: Path) -> None:
        """content_sha256 正确计算。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            _make_rule("test_rule", version="1.0.0"),
        )
        registry = YamlRuleRegistry(rules_dir)
        rules = registry.get_rules(RuleType.CLEANING)
        assert len(rules) == 1
        assert len(rules[0].content_sha256) == 64
        assert rules[0].content_sha256.isalnum()

    def test_version_computed(self, tmp_path: Path) -> None:
        """注册表版本正确计算。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            _make_rule("rule1", version="1.0.0"),
        )
        registry = YamlRuleRegistry(rules_dir)
        assert registry.version.startswith("1.0.0-")
        assert len(registry.version) == len("1.0.0-") + 12

    def test_loaded_at_set(self, tmp_path: Path) -> None:
        """loaded_at 正确设置。"""
        before = datetime.now(UTC)
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            _make_rule("test_rule", version="1.0.0"),
        )
        registry = YamlRuleRegistry(rules_dir)
        after = datetime.now(UTC)
        assert before <= registry.loaded_at <= after

    def test_rule_type_enum(self) -> None:
        """RuleType 枚举值正确。"""
        assert RuleType.CLEANING.value == "cleaning"
        assert RuleType.DIAGNOSIS.value == "diagnosis"
        assert RuleType.WARNING.value == "warning"

    def test_rule_type_error(self) -> None:
        """RuleTypeError 正确构造。"""
        exc = RuleTypeError("invalid", "无效类型")
        assert exc.rule_type == "invalid"
        assert str(exc) == "无效类型"


class TestContentSha256:
    """_content_sha256 辅助函数测试。"""

    def test_sha256_format(self) -> None:
        """SHA256 输出格式正确。"""
        content = {"metric": "temperature", "threshold": 80.0}
        result = _content_sha256(content)
        assert len(result) == 64
        assert result.isalnum()

    def test_deterministic(self) -> None:
        """相同内容产生相同哈希。"""
        content = {"metric": "temperature", "threshold": 80.0}
        h1 = _content_sha256(content)
        h2 = _content_sha256(content)
        assert h1 == h2

    def test_different_content_different_hash(self) -> None:
        """不同内容产生不同哈希。"""
        c1 = {"metric": "temperature", "threshold": 80.0}
        c2 = {"metric": "temperature", "threshold": 90.0}
        assert _content_sha256(c1) != _content_sha256(c2)


class TestYamlRuleRegistryDisabled:
    """测试 disabled 规则。"""

    def test_disabled_rule(self, tmp_path: Path) -> None:
        """禁用规则正确加载。"""
        rules_dir = _write_rule_file(
            tmp_path,
            "cleaning",
            "test.yaml",
            _make_rule("disabled_rule", version="1.0.0", enabled=False),
        )
        registry = YamlRuleRegistry(rules_dir)
        rules = registry.get_rules(RuleType.CLEANING)
        assert len(rules) == 1
        assert rules[0].enabled is False

    def test_enabled_default_true(self, tmp_path: Path) -> None:
        """enabled 默认值为 True。"""
        rules_dir = tmp_path / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        subdir = rules_dir / "cleaning"
        subdir.mkdir(parents=True, exist_ok=True)
        path = subdir / "test.yaml"
        content = {
            "rules": [
                {
                    "name": "test",
                    "version": "1.0.0",
                    "content": {"metric": "temp"},
                }
            ]
        }
        path.write_text(
            yaml.safe_dump(content, sort_keys=True, allow_unicode=True),
            encoding="utf-8",
        )
        registry = YamlRuleRegistry(rules_dir)
        rules = registry.get_rules(RuleType.CLEANING)
        assert rules[0].enabled is True
