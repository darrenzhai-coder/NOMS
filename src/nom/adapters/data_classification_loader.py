"""适配器：加载数据分类与存储规则 YAML（F-DATA-04）。

配置是规则唯一来源（C-DOM-03/05/09）。本模块只做"文件 → 领域对象"的
严格解析：未知键、类型错误、缺字段一律失败，避免拼写错误被静默忽略。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from nom.domain.data_classification import (
    DataCategory,
    DataClassificationCatalog,
    StorageField,
    StorageRule,
    validate_catalog,
)

__all__ = ["DataClassificationConfigError", "load_data_classification"]

_TOP_KEYS = {"data_classification"}
_ROOT_KEYS = {"version", "categories"}
_CATEGORY_KEYS = {"code", "name", "storage_form", "locator", "scope", "fields", "requires_quality"}
_FIELD_KEYS = {"name", "type", "required", "description", "allowed_values"}


class DataClassificationConfigError(ValueError):
    """分类规则配置非法；启动与校验脚本都必须因此失败。"""


def _expect_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise DataClassificationConfigError(f"{where} 必须是映射")
    return value


def _expect_keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise DataClassificationConfigError(f"{where} 含未知键：{', '.join(sorted(unknown))}")


def _expect_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DataClassificationConfigError(f"{where} 必须是非空字符串")
    return value.strip()


def _parse_field(raw: Any, where: str) -> StorageField:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _FIELD_KEYS, where)
    allowed_raw = item.get("allowed_values", [])
    if not isinstance(allowed_raw, list) or any(not isinstance(v, str) for v in allowed_raw):
        raise DataClassificationConfigError(f"{where}.allowed_values 必须是字符串列表")
    required = item.get("required", True)
    if not isinstance(required, bool):
        raise DataClassificationConfigError(f"{where}.required 必须是布尔值")
    try:
        return StorageField(
            name=_expect_str(item.get("name"), f"{where}.name"),
            data_type=_expect_str(item.get("type"), f"{where}.type"),
            required=required,
            description=str(item.get("description", "")),
            allowed_values=tuple(allowed_raw),
        )
    except ValueError as exc:
        raise DataClassificationConfigError(f"{where}: {exc}") from exc


def _parse_rule(raw: Any, where: str) -> StorageRule:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _CATEGORY_KEYS, where)

    code = _expect_str(item.get("code"), f"{where}.code")
    try:
        category = DataCategory(code)
    except ValueError as exc:
        allowed = ", ".join(c.value for c in DataCategory)
        raise DataClassificationConfigError(
            f"{where}.code={code!r} 非法；允许值：{allowed}"
        ) from exc

    scope_raw = item.get("scope", [])
    if not isinstance(scope_raw, list) or any(not isinstance(v, str) for v in scope_raw):
        raise DataClassificationConfigError(f"{where}.scope 必须是字符串列表")

    fields_raw = item.get("fields", [])
    if not isinstance(fields_raw, list) or not fields_raw:
        raise DataClassificationConfigError(f"{where}.fields 必须是非空列表")

    requires_quality = item.get("requires_quality", False)
    if not isinstance(requires_quality, bool):
        raise DataClassificationConfigError(f"{where}.requires_quality 必须是布尔值")

    try:
        return StorageRule(
            category=category,
            name=_expect_str(item.get("name"), f"{where}.name"),
            storage_form=_expect_str(item.get("storage_form"), f"{where}.storage_form"),
            locator=_expect_str(item.get("locator"), f"{where}.locator"),
            scope=tuple(v.strip() for v in scope_raw),
            fields=tuple(
                _parse_field(field, f"{where}.fields[{index}]")
                for index, field in enumerate(fields_raw)
            ),
            requires_quality=requires_quality,
        )
    except ValueError as exc:
        raise DataClassificationConfigError(f"{where}: {exc}") from exc


def load_data_classification(path: Path) -> DataClassificationCatalog:
    """从 YAML 读取并校验分类目录；任何问题都抛配置错误。"""
    if not path.is_file():
        raise DataClassificationConfigError(f"分类规则配置不存在：{path}")
    text = path.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise DataClassificationConfigError(f"分类规则配置 YAML 解析失败：{exc}") from exc

    root = _expect_mapping(raw, "根节点")
    _expect_keys(root, _TOP_KEYS, "根节点")
    section = _expect_mapping(root.get("data_classification"), "data_classification")
    _expect_keys(section, _ROOT_KEYS, "data_classification")

    categories_raw = section.get("categories")
    if not isinstance(categories_raw, list) or not categories_raw:
        raise DataClassificationConfigError("data_classification.categories 必须是非空列表")

    try:
        catalog = DataClassificationCatalog(
            version=_expect_str(section.get("version"), "data_classification.version"),
            rules=tuple(
                _parse_rule(item, f"data_classification.categories[{index}]")
                for index, item in enumerate(categories_raw)
            ),
        )
    except ValueError as exc:
        raise DataClassificationConfigError(f"分类目录非法：{exc}") from exc

    issues = validate_catalog(catalog)
    if issues:
        raise DataClassificationConfigError("分类目录校验失败：\n- " + "\n- ".join(issues))
    return catalog
