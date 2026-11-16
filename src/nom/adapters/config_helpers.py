"""配置读取与类型转换的底层工具（C-ARCH-15）。

从 ``config_loader`` 拆出，避免单文件超过 400 有效行红线；
本模块只依赖标准库与 PyYAML，不导入 ``nom.application``，避免循环依赖。
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

__all__ = [
    "ConfigError",
    "expand",
    "optional_path",
    "optional_str",
    "read_yaml",
    "require_bool",
    "require_float",
    "require_int",
    "require_str",
    "section",
]


class ConfigError(Exception):
    """配置读取或类型转换失败。"""


def read_yaml(path: Path) -> dict[str, Any]:
    """读取 YAML 文件并要求顶层为映射。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"无法读取配置文件 {path}：{exc}") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"配置文件 {path} 不是合法 YAML：{exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"配置文件 {path} 的顶层必须是映射")
    return data


def deep_merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """递归合并字典；``override`` 中的 ``None`` 表示沿用基础值。"""
    merged = dict(base)
    for key, value in override.items():
        if value is None:
            continue
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, Mapping):
            merged[key] = deep_merge(current, value)
        else:
            merged[key] = value
    return merged


def section(data: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    """取一个配置段，缺省为空映射，类型错误则报错。"""
    value = data.get(name, {})
    if not isinstance(value, Mapping):
        raise ConfigError(f"配置段 {name} 必须是映射")
    return value


def require_str(section_data: Mapping[str, Any], key: str, default: str) -> str:
    value = section_data.get(key, default)
    if not isinstance(value, str):
        raise ConfigError(f"{key} 必须是字符串")
    return value


def optional_str(section_data: Mapping[str, Any], key: str) -> str | None:
    """读取可选字符串；``null`` 与空串都归一为 ``None``。"""
    value = section_data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"{key} 必须是字符串或 null")
    stripped = value.strip()
    return stripped or None


def require_int(section_data: Mapping[str, Any], key: str, default: int) -> int:
    value = section_data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{key} 必须是整数")
    return value


def require_float(section_data: Mapping[str, Any], key: str, default: float) -> float:
    value = section_data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ConfigError(f"{key} 必须是数值")
    return float(value)


def require_bool(section_data: Mapping[str, Any], key: str, default: bool) -> bool:
    value = section_data.get(key, default)
    if not isinstance(value, bool):
        raise ConfigError(f"{key} 必须是布尔值")
    return value


def optional_path(section_data: Mapping[str, Any], key: str) -> Path | None:
    value = section_data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"{key} 必须是路径字符串或 null")
    return Path(value)


def expand(value: str, data_dir: Path) -> Path:
    """展开 ``${DATA_DIR}`` 占位符并返回绝对化路径。"""
    expanded = value.replace("${DATA_DIR}", str(data_dir))
    path = Path(expanded)
    return path if path.is_absolute() else (data_dir / path).resolve()
