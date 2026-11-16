"""适配器：加载清洗规则 YAML 文件（F-SYS-01、C-DOM-03/05/09）。

配置是规则唯一来源（C-DOM-03）。本模块扫描 ``rules.dir`` 目录下
所有 ``.yaml``/``.yml`` 文件，解析为 ``RuleSet`` 值对象。

未知键、类型错误、缺字段一律失败，避免拼写错误被静默忽略。
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from nom.domain.fault import Severity
from nom.domain.rule import Rule, RuleCondition, RuleSet, RuleWhen

__all__ = ["RulesConfigError", "load_rules"]

_TOP_KEYS = {"rules"}
_RULE_KEYS = {
    "id",
    "version",
    "condition",
    "fault_hint",
    "severity",
    "sustain_seconds",
    "cooldown_seconds",
    "enabled",
    "updated_at",
}
_CONDITION_KEYS = {"metric", "when", "threshold", "range_min", "range_max", "window_seconds"}


class RulesConfigError(ValueError):
    """规则配置非法；启动与校验脚本都必须因此失败。"""


def _expect_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RulesConfigError(f"{where} 必须是映射")
    return value


def _expect_keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise RulesConfigError(f"{where} 含未知键：{', '.join(sorted(unknown))}")


def _expect_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RulesConfigError(f"{where} 必须是非空字符串")
    return value.strip()


def _expect_float(value: Any, where: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise RulesConfigError(f"{where} 必须是数值") from exc


def _expect_int(value: Any, where: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise RulesConfigError(f"{where} 必须是整数") from exc


def _expect_bool(value: Any, where: str, default: bool = True) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise RulesConfigError(f"{where} 必须是布尔值")
    return value


def _parse_when(value: Any, where: str) -> RuleWhen:
    s = _expect_str(value, where)
    try:
        return RuleWhen(s)
    except ValueError as exc:
        allowed = ", ".join(w.value for w in RuleWhen)
        raise RulesConfigError(f"{where}={s!r} 非法；允许值：{allowed}") from exc


def _parse_severity(value: Any, where: str) -> Severity:
    s = _expect_str(value, where)
    try:
        return Severity(s)
    except ValueError as exc:
        allowed = ", ".join(sev.value for sev in Severity)
        raise RulesConfigError(f"{where}={s!r} 非法；允许值：{allowed}") from exc


def _parse_condition(raw: Any, where: str) -> RuleCondition:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _CONDITION_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    when = _parse_when(item.get("when"), f"{where}.when")

    kwargs: dict[str, Any] = {"metric": metric, "when": when}

    if "threshold" in item:
        kwargs["threshold"] = _expect_float(item["threshold"], f"{where}.threshold")
    if "range_min" in item:
        kwargs["range_min"] = _expect_float(item["range_min"], f"{where}.range_min")
    if "range_max" in item:
        kwargs["range_max"] = _expect_float(item["range_max"], f"{where}.range_max")
    if "window_seconds" in item:
        ws = item["window_seconds"]
        if ws is not None:
            kwargs["window_seconds"] = _expect_int(ws, f"{where}.window_seconds")

    try:
        return RuleCondition(**kwargs)
    except ValueError as exc:
        raise RulesConfigError(f"{where}: {exc}") from exc


def _content_sha256(rule: dict[str, Any]) -> str:
    """计算规则内容的 SHA-256（用于版本链，C-DATA-02）。"""
    serializable: dict[str, Any] = dict(rule)
    cond = rule.get("condition")
    if isinstance(cond, RuleCondition):
        serializable["condition"] = {
            "metric": cond.metric,
            "when": cond.when.value,
            "threshold": cond.threshold,
            "range_min": cond.range_min,
            "range_max": cond.range_max,
            "window_seconds": cond.window_seconds,
        }
    canonical = yaml.safe_dump(serializable, sort_keys=True, allow_unicode=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_rule(raw: Any, where: str) -> Rule:
    item = _expect_mapping(raw, where)

    _expect_keys(item, _RULE_KEYS, where)

    condition = _parse_condition(item["condition"], f"{where}.condition")
    rule_dict = dict(item)
    rule_dict["condition"] = condition

    rule_id = _expect_str(item.get("id"), f"{where}.id")
    version = _expect_str(item.get("version"), f"{where}.version")
    fault_hint = _expect_str(item.get("fault_hint"), f"{where}.fault_hint")
    severity = _parse_severity(item.get("severity"), f"{where}.severity")
    enabled = _expect_bool(item.get("enabled"), f"{where}.enabled", default=True)

    sustain_seconds = 0
    if "sustain_seconds" in item:
        sustain_seconds = _expect_int(item["sustain_seconds"], f"{where}.sustain_seconds")
        if sustain_seconds < 0:
            raise RulesConfigError(f"{where}.sustain_seconds 必须 >= 0")

    cooldown_seconds = 0
    if "cooldown_seconds" in item:
        cooldown_seconds = _expect_int(item["cooldown_seconds"], f"{where}.cooldown_seconds")
        if cooldown_seconds < 0:
            raise RulesConfigError(f"{where}.cooldown_seconds 必须 >= 0")

    updated_at = None
    if "updated_at" in item and item["updated_at"] is not None:
        try:
            updated_at = datetime.fromisoformat(
                _expect_str(item["updated_at"], f"{where}.updated_at")
            )
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=UTC)
        except ValueError as exc:
            raise RulesConfigError(f"{where}.updated_at 必须是 ISO 8601 格式") from exc

    try:
        return Rule(
            id=rule_id,
            version=version,
            content_sha256=_content_sha256(rule_dict),
            condition=condition,
            fault_hint=fault_hint,
            severity=severity,
            sustain_seconds=sustain_seconds,
            cooldown_seconds=cooldown_seconds,
            enabled=enabled,
            updated_at=updated_at,
        )
    except ValueError as exc:
        raise RulesConfigError(f"{where}: {exc}") from exc


def _load_yaml_file(path: Path) -> list[dict[str, Any]]:
    """加载单个 YAML 文件，返回规则列表。"""
    if not path.is_file():
        raise RulesConfigError(f"规则文件不存在：{path}")

    text = path.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RulesConfigError(f"规则文件 YAML 解析失败 {path}: {exc}") from exc

    if raw is None:
        return []

    root = _expect_mapping(raw, f"根节点 ({path.name})")
    _expect_keys(root, _TOP_KEYS, f"根节点 ({path.name})")

    section = _expect_mapping(root.get("rules"), f"rules ({path.name})")
    rules_raw = section.get("items")
    if not isinstance(rules_raw, list):
        raise RulesConfigError(f"rules.items 必须是列表 ({path.name})")

    return rules_raw


_NON_RULE_FILES = frozenset({"cleaning.yaml", "cleaning.yml", "feature.yaml", "feature.yml"})


def load_rules(rules_dir: Path) -> RuleSet:
    """扫描目录并加载所有规则文件。

    参数：
        rules_dir: 规则目录（对应 ``rules.dir`` 配置）。

    返回：
        合并后的 ``RuleSet``；目录不存在或为空时返回空规则集。

    抛出：
        RulesConfigError: 任何文件解析失败。
    """
    if not rules_dir.is_dir():
        return RuleSet(
            version="0.0.0-empty",
            generated_at=datetime.now(UTC),
            rules=(),
        )

    # cleaning/feature 由各自装配器加载，不得作为预警规则误读。
    yaml_files = [
        p
        for p in (
            *sorted(rules_dir.glob("*.yaml"), key=lambda x: x.name.lower()),
            *sorted(rules_dir.glob("*.yml"), key=lambda x: x.name.lower()),
        )
        if p.name.lower() not in _NON_RULE_FILES
    ]

    all_rules: list[Rule] = []
    seen_ids: dict[str, str] = {}

    for yaml_file in yaml_files:
        rules_raw = _load_yaml_file(yaml_file)
        for idx, raw in enumerate(rules_raw):
            where = f"{yaml_file.name}[{idx}]"
            rule = _parse_rule(raw, where)
            if rule.id in seen_ids:
                raise RulesConfigError(f"规则 id={rule.id!r} 重复：{seen_ids[rule.id]} 与 {where}")
            seen_ids[rule.id] = where
            all_rules.append(rule)

    return RuleSet(
        version="1.0.0",
        generated_at=datetime.now(UTC),
        rules=tuple(all_rules),
    )
