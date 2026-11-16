"""适配器：YAML 规则注册表实现（F-SYS-01、C-DOM-03/05/09）。

扫描 ``config/rules/`` 下按子目录分组的规则 YAML 文件，
解析为 ``RuleEntry`` 并注册到内存。
承接 GB/T 46129—2025 6.1.3.3（规则配置管理）、7.3.7（规则版本追溯）。
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from nom.domain.rule_registry import (
    RuleEntry,
    RuleType,
    RuleTypeError,
)

__all__ = [
    "RuleRegistryConfigError",
    "YamlRuleRegistry",
]

_LOGGER = logging.getLogger("nom.adapters.rule_registry")

_RULE_TYPES = {RuleType.CLEANING, RuleType.DIAGNOSIS, RuleType.WARNING}
_RULE_KEYS = {"name", "type", "version", "enabled", "content"}


class RuleRegistryConfigError(ValueError):
    """规则注册表配置非法；启动与校验脚本都必须因此失败。"""


def _expect_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RuleRegistryConfigError(f"{where} 必须是映射")
    return value


def _expect_keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise RuleRegistryConfigError(f"{where} 含未知键：{', '.join(sorted(unknown))}")


def _expect_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RuleRegistryConfigError(f"{where} 必须是非空字符串")
    return value.strip()


def _expect_bool(value: Any, where: str, default: bool = True) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise RuleRegistryConfigError(f"{where} 必须是布尔值")
    return value


def _content_sha256(content: dict[str, Any]) -> str:
    """计算规则内容的 SHA-256（C-DATA-02）。"""
    canonical = yaml.safe_dump(content, sort_keys=True, allow_unicode=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_rule_entry(raw: Any, where: str, rule_type: RuleType) -> RuleEntry:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _RULE_KEYS, where)

    name = _expect_str(item.get("name"), f"{where}.name")
    version = _expect_str(item.get("version"), f"{where}.version")
    enabled = _expect_bool(item.get("enabled"), f"{where}.enabled", default=True)
    content = item.get("content")
    if not isinstance(content, dict):
        raise RuleRegistryConfigError(f"{where}.content 必须是映射")

    content_sha256 = _content_sha256(content)

    try:
        return RuleEntry(
            name=name,
            type=rule_type,
            version=version,
            content_sha256=content_sha256,
            loaded_at=datetime.now(UTC),
            path=where,
            enabled=enabled,
        )
    except ValueError as exc:
        raise RuleRegistryConfigError(f"{where}: {exc}") from exc


def _load_yaml_file(path: Path) -> list[dict[str, Any]]:
    """加载单个 YAML 文件，返回规则内容列表。"""
    if not path.is_file():
        raise RuleRegistryConfigError(f"规则文件不存在：{path}")

    text = path.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RuleRegistryConfigError(f"规则文件 YAML 解析失败 {path}: {exc}") from exc

    if raw is None:
        return []

    root = _expect_mapping(raw, f"根节点 ({path.name})")
    rules_raw = root.get("rules")
    if not isinstance(rules_raw, list):
        raise RuleRegistryConfigError(f"rules 必须是列表 ({path.name})")

    return rules_raw


class YamlRuleRegistry:
    """YAML 规则注册表实现。

    按子目录扫描 ``config/rules/`` 下所有 YAML 文件，
    按 ``cleaning/``、``diagnosis/``、``warning/`` 分组。
    """

    def __init__(self, rules_dir: Path) -> None:
        self._rules_dir = rules_dir
        self._entries: dict[RuleType, dict[str, RuleEntry]] = {}
        self._loaded_at: datetime = datetime.now(UTC)
        self._version: str = "0.0.0-empty"
        self._load()

    def _load(self) -> None:
        """加载所有规则文件。"""
        entries: dict[RuleType, dict[str, RuleEntry]] = {
            RuleType.CLEANING: {},
            RuleType.DIAGNOSIS: {},
            RuleType.WARNING: {},
        }

        if not self._rules_dir.is_dir():
            _LOGGER.debug("规则目录不存在：%s", self._rules_dir)
            self._entries = entries
            self._loaded_at = datetime.now(UTC)
            return

        # 按子目录分组扫描
        for rule_type in _RULE_TYPES:
            subdir = self._rules_dir / rule_type.value
            if not subdir.is_dir():
                continue

            yaml_files = sorted(p for p in subdir.glob("*.yaml") if p.is_file()) + sorted(
                p for p in subdir.glob("*.yml") if p.is_file()
            )

            for yaml_file in yaml_files:
                try:
                    rules_raw = _load_yaml_file(yaml_file)
                except RuleRegistryConfigError as exc:
                    _LOGGER.error("规则文件加载失败：%s", exc)
                    raise

                for idx, raw in enumerate(rules_raw):
                    where = f"{rule_type.value}/{yaml_file.name}[{idx}]"
                    entry = _parse_rule_entry(raw, where, rule_type)

                    if entry.name in entries[rule_type]:
                        existing = entries[rule_type][entry.name]
                        raise RuleRegistryConfigError(
                            f"规则名称={entry.name!r} 重复：{existing.path} 与 {where}"
                        )

                    entries[rule_type][entry.name] = entry

        self._entries = entries
        self._loaded_at = datetime.now(UTC)
        self._version = self._compute_version()

        _LOGGER.info(
            "规则注册表加载完成：cleaning=%d, diagnosis=%d, warning=%d, version=%s",
            len(entries[RuleType.CLEANING]),
            len(entries[RuleType.DIAGNOSIS]),
            len(entries[RuleType.WARNING]),
            self._version,
        )

    def _compute_version(self) -> str:
        """计算注册表版本（基于所有条目 content_sha256 的聚合哈希）。"""
        all_hashes: list[str] = []
        for rule_type in _RULE_TYPES:
            for name in sorted(self._entries[rule_type]):
                entry = self._entries[rule_type][name]
                all_hashes.append(f"{entry.type.value}:{entry.name}:{entry.content_sha256}")

        if not all_hashes:
            return "0.0.0-empty"

        combined = "\n".join(all_hashes).encode("utf-8")
        digest = hashlib.sha256(combined).hexdigest()[:12]
        return f"1.0.0-{digest}"

    def get_rules(self, rule_type: RuleType | None = None) -> tuple[RuleEntry, ...]:
        if rule_type is None:
            all_entries: list[RuleEntry] = []
            for rt in _RULE_TYPES:
                all_entries.extend(self._entries[rt].values())
            return tuple(sorted(all_entries, key=lambda e: (e.type.value, e.name)))

        if rule_type not in _RULE_TYPES:
            raise RuleTypeError(rule_type.value, f"未知规则类型：{rule_type}")

        return tuple(sorted(self._entries[rule_type].values(), key=lambda e: e.name))

    def get_rule(self, name: str, rule_type: RuleType) -> RuleEntry | None:
        if rule_type not in _RULE_TYPES:
            raise RuleTypeError(rule_type.value, f"未知规则类型：{rule_type}")
        return self._entries[rule_type].get(name)

    def reload(self) -> None:
        _LOGGER.info("重新加载规则注册表...")
        self._load()

    def validate(self, entry: RuleEntry) -> tuple[str, ...]:
        issues: list[str] = []

        if not entry.name.strip():
            issues.append("规则名称不能为空")

        if entry.type not in _RULE_TYPES:
            issues.append(f"未知规则类型：{entry.type}")

        if not entry.version.strip():
            issues.append("规则版本号不能为空")

        if not entry.content_sha256 or len(entry.content_sha256) != 64:
            issues.append("content_sha256 必须为 64 位十六进制字符串")

        # 校验 content_sha256 是否为有效十六进制
        try:
            int(entry.content_sha256, 16)
        except ValueError:
            issues.append("content_sha256 必须为有效的十六进制字符串")

        return tuple(issues)

    @property
    def loaded_at(self) -> datetime:
        return self._loaded_at

    @property
    def version(self) -> str:
        return self._version
