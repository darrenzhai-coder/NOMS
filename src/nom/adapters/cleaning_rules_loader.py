"""适配器：加载清洗规则 YAML（F-EQ-03、F-SYS-01、C-DOM-03/05/09）。

配置是规则唯一来源（C-DOM-03）。本模块扫描 ``cleaning.yaml`` 文件，
解析为 ``CleaningRules`` 值对象。

未知键、类型错误、缺字段一律失败，避免拼写错误被静默忽略。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from nom.domain.cleaning_rules import (
    CleaningRules,
    NormalizationMethod,
    NormalizationRule,
    OutlierDetectionMethod,
    OutlierDetectionRule,
    QualityGateMethod,
    QualityGateRule,
)

__all__ = ["CleaningRulesConfigError", "load_cleaning_rules"]

_TOP_KEYS = {"cleaning"}
_CLEANING_KEYS = {"version", "normalization", "outlier_detection", "quality_gate"}
_NORM_KEYS = {"metric", "method", "range_min", "range_max", "window_size", "iqr_multiplier"}
_OUTLIER_KEYS = {"metric", "method", "multiplier", "threshold", "window_size"}
_QUALITY_GATE_KEYS = {"metric", "method", "range_min", "range_max", "threshold", "min_consecutive"}


class CleaningRulesConfigError(ValueError):
    """清洗规则配置非法；启动与校验脚本都必须因此失败。"""


def _expect_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CleaningRulesConfigError(f"{where} 必须是映射")
    return value


def _expect_keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise CleaningRulesConfigError(f"{where} 含未知键：{', '.join(sorted(unknown))}")


def _expect_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CleaningRulesConfigError(f"{where} 必须是非空字符串")
    return value.strip()


def _expect_float(value: Any, where: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise CleaningRulesConfigError(f"{where} 必须是数值") from exc


def _expect_int(value: Any, where: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise CleaningRulesConfigError(f"{where} 必须是整数") from exc


def _parse_normalization_method(value: Any, where: str) -> NormalizationMethod:
    s = _expect_str(value, where)
    try:
        return NormalizationMethod(s)
    except ValueError as exc:
        allowed = ", ".join(m.value for m in NormalizationMethod)
        raise CleaningRulesConfigError(f"{where}={s!r} 非法；允许值：{allowed}") from exc


def _parse_outlier_method(value: Any, where: str) -> OutlierDetectionMethod:
    s = _expect_str(value, where)
    try:
        return OutlierDetectionMethod(s)
    except ValueError as exc:
        allowed = ", ".join(m.value for m in OutlierDetectionMethod)
        raise CleaningRulesConfigError(f"{where}={s!r} 非法；允许值：{allowed}") from exc


def _parse_quality_gate_method(value: Any, where: str) -> QualityGateMethod:
    s = _expect_str(value, where)
    try:
        return QualityGateMethod(s)
    except ValueError as exc:
        allowed = ", ".join(m.value for m in QualityGateMethod)
        raise CleaningRulesConfigError(f"{where}={s!r} 非法；允许值：{allowed}") from exc


def _parse_normalization_rule(raw: Any, where: str) -> NormalizationRule:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _NORM_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    method = _parse_normalization_method(item.get("method"), f"{where}.method")

    kwargs: dict[str, Any] = {"metric": metric, "method": method}

    if "range_min" in item:
        kwargs["range_min"] = _expect_float(item["range_min"], f"{where}.range_min")
    if "range_max" in item:
        kwargs["range_max"] = _expect_float(item["range_max"], f"{where}.range_max")
    if "window_size" in item:
        kwargs["window_size"] = _expect_int(item["window_size"], f"{where}.window_size")
    if "iqr_multiplier" in item:
        kwargs["iqr_multiplier"] = _expect_float(item["iqr_multiplier"], f"{where}.iqr_multiplier")

    try:
        return NormalizationRule(**kwargs)
    except ValueError as exc:
        raise CleaningRulesConfigError(f"{where}: {exc}") from exc


def _parse_outlier_rule(raw: Any, where: str) -> OutlierDetectionRule:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _OUTLIER_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    method = _parse_outlier_method(item.get("method"), f"{where}.method")

    kwargs: dict[str, Any] = {"metric": metric, "method": method}

    if "multiplier" in item:
        kwargs["multiplier"] = _expect_float(item["multiplier"], f"{where}.multiplier")
    if "threshold" in item:
        kwargs["threshold"] = _expect_float(item["threshold"], f"{where}.threshold")
    if "window_size" in item:
        kwargs["window_size"] = _expect_int(item["window_size"], f"{where}.window_size")

    try:
        return OutlierDetectionRule(**kwargs)
    except ValueError as exc:
        raise CleaningRulesConfigError(f"{where}: {exc}") from exc


def _parse_quality_gate_rule(raw: Any, where: str) -> QualityGateRule:
    """解析单条质量门规则。"""
    item = _expect_mapping(raw, where)
    _expect_keys(item, _QUALITY_GATE_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    method = _parse_quality_gate_method(item.get("method"), f"{where}.method")

    kwargs: dict[str, Any] = {"metric": metric, "method": method}

    if "range_min" in item:
        kwargs["range_min"] = _expect_float(item["range_min"], f"{where}.range_min")
    if "range_max" in item:
        kwargs["range_max"] = _expect_float(item["range_max"], f"{where}.range_max")
    if "threshold" in item:
        kwargs["threshold"] = _expect_float(item["threshold"], f"{where}.threshold")
    if "min_consecutive" in item:
        kwargs["min_consecutive"] = _expect_int(item["min_consecutive"], f"{where}.min_consecutive")

    try:
        return QualityGateRule(**kwargs)
    except ValueError as exc:
        raise CleaningRulesConfigError(f"{where}: {exc}") from exc


def load_cleaning_rules(path: Path) -> CleaningRules:
    """从 YAML 读取并校验清洗规则；任何问题都抛配置错误。"""
    if not path.is_file():
        raise CleaningRulesConfigError(f"清洗规则配置不存在：{path}")

    text = path.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise CleaningRulesConfigError(f"清洗规则配置 YAML 解析失败：{exc}") from exc

    if raw is None:
        raise CleaningRulesConfigError("清洗规则配置为空")

    root = _expect_mapping(raw, "根节点")
    _expect_keys(root, _TOP_KEYS, "根节点")

    section = _expect_mapping(root.get("cleaning"), "cleaning")
    _expect_keys(section, _CLEANING_KEYS, "cleaning")

    version = _expect_str(section.get("version"), "cleaning.version")

    norm_raw = section.get("normalization", [])
    if not isinstance(norm_raw, list):
        raise CleaningRulesConfigError("cleaning.normalization 必须是列表")

    outlier_raw = section.get("outlier_detection", [])
    if not isinstance(outlier_raw, list):
        raise CleaningRulesConfigError("cleaning.outlier_detection 必须是列表")

    quality_gate_raw = section.get("quality_gate", [])
    if not isinstance(quality_gate_raw, list):
        raise CleaningRulesConfigError("cleaning.quality_gate 必须是列表")

    normalization_rules = tuple(
        _parse_normalization_rule(item, f"cleaning.normalization[{index}]")
        for index, item in enumerate(norm_raw)
    )

    outlier_rules = tuple(
        _parse_outlier_rule(item, f"cleaning.outlier_detection[{index}]")
        for index, item in enumerate(outlier_raw)
    )

    quality_gate_rules = tuple(
        _parse_quality_gate_rule(item, f"cleaning.quality_gate[{index}]")
        for index, item in enumerate(quality_gate_raw)
    )

    try:
        rules = CleaningRules(
            version=version,
            normalization=normalization_rules,
            outlier_detection=outlier_rules,
            quality_gate=quality_gate_rules,
        )
    except ValueError as exc:
        raise CleaningRulesConfigError(f"清洗规则非法：{exc}") from exc

    return rules
