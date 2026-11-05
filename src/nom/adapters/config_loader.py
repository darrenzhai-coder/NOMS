"""配置加载：YAML 分层 + 环境变量 + CLI 覆盖（C-ARCH-15）。

优先级（低 → 高）：``default.yaml`` → 同目录 ``local.yaml`` → 环境变量 → CLI。
本模块是唯一允许读取 YAML 与环境变量的地方；结果统一转成
``nom.application.config.Settings`` 不可变模型。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from nom import __version__
from nom.application.config import (
    AnalysisConfig,
    AppConfig,
    AuthConfig,
    ConcurrencyConfig,
    ConfigIssue,
    DataConfig,
    DiagnosisConfig,
    LoggingConfig,
    PlatformConfig,
    QualityGateConfig,
    RulesConfig,
    Settings,
)
from nom.ports.platform import Platform

__all__ = ["ConfigError", "load_settings", "resolve_default_config"]

_ENV_PREFIX = "NOM_"
_KNOWN_SECTIONS = {
    "app",
    "platform",
    "data",
    "diagnosis",
    "rules",
    "analysis",
    "logging",
    "auth",
    "concurrency",
}


class ConfigError(Exception):
    """配置读取或类型转换失败。"""


def resolve_default_config() -> Path:
    """返回内置 ``config/default.yaml`` 路径。

    开发态取仓库根目录；打包后由 ``bootstrap`` 通过 ``--config`` 显式传入。
    """
    candidate = Path(__file__).resolve().parents[3] / "config" / "default.yaml"
    if candidate.is_file():
        return candidate
    fallback = Path.cwd() / "config" / "default.yaml"
    if fallback.is_file():
        return fallback
    raise ConfigError(f"未找到默认配置文件：{candidate} 或 {fallback}")


def _read_yaml(path: Path) -> dict[str, Any]:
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


def _deep_merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """递归合并字典；``override`` 中的 ``None`` 表示沿用基础值。"""
    merged = dict(base)
    for key, value in override.items():
        if value is None:
            continue
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, Mapping):
            merged[key] = _deep_merge(current, value)
        else:
            merged[key] = value
    return merged


def _section(data: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    """取一个配置段，缺省为空映射，类型错误则报错。"""
    value = data.get(name, {})
    if not isinstance(value, Mapping):
        raise ConfigError(f"配置段 {name} 必须是映射")
    return value


def _require_str(section: Mapping[str, Any], key: str, default: str) -> str:
    value = section.get(key, default)
    if not isinstance(value, str):
        raise ConfigError(f"{key} 必须是字符串")
    return value


def _optional_str(section: Mapping[str, Any], key: str) -> str | None:
    """读取可选字符串；``null`` 与空串都归一为 ``None``。"""
    value = section.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"{key} 必须是字符串或 null")
    stripped = value.strip()
    return stripped or None


def _require_int(section: Mapping[str, Any], key: str, default: int) -> int:
    value = section.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{key} 必须是整数")
    return value


def _require_float(section: Mapping[str, Any], key: str, default: float) -> float:
    value = section.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ConfigError(f"{key} 必须是数值")
    return float(value)


def _require_bool(section: Mapping[str, Any], key: str, default: bool) -> bool:
    value = section.get(key, default)
    if not isinstance(value, bool):
        raise ConfigError(f"{key} 必须是布尔值")
    return value


def _optional_path(section: Mapping[str, Any], key: str) -> Path | None:
    value = section.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"{key} 必须是路径字符串或 null")
    return Path(value)


def _expand(value: str, data_dir: Path) -> Path:
    """展开 ``${DATA_DIR}`` 占位符并返回绝对化路径。"""
    expanded = value.replace("${DATA_DIR}", str(data_dir))
    path = Path(expanded)
    return path if path.is_absolute() else (data_dir / path).resolve()


def _build_quality_gate(section: Mapping[str, Any]) -> QualityGateConfig:
    gate = _section(section, "quality_gate")
    return QualityGateConfig(
        range_check=_require_bool(gate, "range_check", True),
        jump_rate_limit=_require_float(gate, "jump_rate_limit", 0.25),
        flatline_points=_require_int(gate, "flatline_points", 10),
    )


def _build_data(section: Mapping[str, Any], data_dir: Path) -> DataConfig:
    return DataConfig(
        db_path=_expand(_require_str(section, "db_path", "${DATA_DIR}/db/nom.db"), data_dir),
        ts_dir=_expand(_require_str(section, "ts_dir", "${DATA_DIR}/ts"), data_dir),
        retention_days=_require_int(section, "retention_days", 90),
        backup_dir=_expand(_require_str(section, "backup_dir", "${DATA_DIR}/db/backups"), data_dir),
        backup_keep=_require_int(section, "backup_keep", 7),
        quality_gate=_build_quality_gate(section),
    )


def _build_diagnosis(section: Mapping[str, Any]) -> DiagnosisConfig:
    confidence = _section(section, "confidence")
    weights = _section(section, "health_weights")
    return DiagnosisConfig(
        confidence_high=_require_float(confidence, "high", 0.75),
        confidence_low=_require_float(confidence, "low", 0.45),
        min_valid_sensors=_require_int(section, "min_valid_sensors", 4),
        health_weights=(
            _require_int(weights, "anomaly", 30),
            _require_int(weights, "fault_prob", 25),
            _require_int(weights, "life_consumed", 25),
            _require_int(weights, "rul_low", 20),
        ),
    )


def _build_logging(section: Mapping[str, Any]) -> LoggingConfig:
    rotate = _section(section, "file_rotate")
    return LoggingConfig(
        level=_require_str(section, "level", "INFO"),
        json=_require_bool(section, "json", True),
        max_bytes=_require_int(rotate, "max_bytes", 52_428_800),
        backup_count=_require_int(rotate, "backup_count", 14),
        target=_require_str(section, "target", "file"),
    )


def _build_auth(section: Mapping[str, Any]) -> AuthConfig:
    return AuthConfig(
        enabled=_require_bool(section, "enabled", True),
        session_timeout_minutes=_require_int(section, "session_timeout_minutes", 60),
        cookie_name=_require_str(section, "cookie_name", "nom_session"),
        cookie_secure=_require_str(section, "cookie_secure", "auto"),
        csrf_enabled=_require_bool(section, "csrf_enabled", True),
        max_failed_attempts=_require_int(section, "max_failed_attempts", 5),
        lockout_minutes=_require_int(section, "lockout_minutes", 15),
        bootstrap_admin=_require_str(section, "bootstrap_admin", "random"),
    )


def _apply_env(raw: dict[str, Any]) -> dict[str, Any]:
    """把 ``NOM_*`` 环境变量合并进原始配置（只覆盖已定义的关键项）。"""
    env_map: tuple[tuple[str, str, type], ...] = (
        ("NOM_HOST", "listen_host", str),
        ("NOM_PORT", "listen_port", int),
        ("NOM_LOG_LEVEL", "log_level", str),
        ("NOM_NO_BROWSER", "no_browser", bool),
        ("NOM_STRICT_PORT", "strict_port", bool),
        ("NOM_PROBE_TOKEN", "probe_token", str),
    )
    app = dict(raw.get("app") or {})
    logging_section = dict(raw.get("logging") or {})
    for env_name, key, kind in env_map:
        value = os.environ.get(env_name)
        if value is None:
            continue
        parsed: object
        if kind is bool:
            parsed = value.strip().lower() in {"1", "true", "yes", "on"}
        elif kind is int:
            try:
                parsed = int(value)
            except ValueError as exc:
                raise ConfigError(f"环境变量 {env_name} 必须是整数") from exc
        else:
            parsed = value
        if key == "log_level":
            logging_section["level"] = parsed
        elif key == "no_browser":
            app["open_browser"] = "never" if parsed else "auto"
        else:
            app[key] = parsed
    raw["app"] = app
    if logging_section:
        raw["logging"] = logging_section
    return raw


def load_settings(
    platform: Platform,
    config_path: Path | None = None,
    cli_overrides: Mapping[str, Any] | None = None,
) -> Settings:
    """按优先级加载并校验配置。

    ``cli_overrides`` 只接受已确认的键：``listen_host``/``listen_port``/
    ``data_dir``/``log_level``/``open_browser``/``strict_port``。
    """
    default_path = config_path or resolve_default_config()
    raw = _read_yaml(default_path)
    unknown = set(raw) - _KNOWN_SECTIONS
    if unknown:
        raise ConfigError(f"配置文件包含未知配置段：{sorted(unknown)}")

    local_path = default_path.parent / "local.yaml"
    if local_path.is_file():
        raw = _deep_merge(raw, _read_yaml(local_path))

    raw = _apply_env(raw)
    overrides = dict(cli_overrides or {})

    app_section = dict(_section(raw, "app"))
    platform_section = dict(_section(raw, "platform"))

    data_dir_value = overrides.get("data_dir") or platform_section.get("data_dir")
    data_dir = Path(str(data_dir_value)) if data_dir_value else platform.data_dir()
    data_dir = data_dir.resolve()

    if "listen_host" in overrides:
        app_section["listen_host"] = overrides["listen_host"]
    if "listen_port" in overrides:
        app_section["listen_port"] = overrides["listen_port"]
    if "open_browser" in overrides:
        app_section["open_browser"] = overrides["open_browser"]
    if "strict_port" in overrides:
        app_section["strict_port"] = overrides["strict_port"]

    logging_section = dict(_section(raw, "logging"))
    if "log_level" in overrides:
        logging_section["level"] = str(overrides["log_level"]).upper()

    settings = Settings(
        app=AppConfig(
            name=_require_str(app_section, "name", "NOM"),
            # 版本号以包元数据为准，忽略配置文件中的同名字段（避免漂移）。
            version=__version__,
            listen_host=_require_str(app_section, "listen_host", "127.0.0.1"),
            listen_port=_require_int(app_section, "listen_port", 8080),
            strict_port=_require_bool(app_section, "strict_port", False),
            open_browser=_require_str(app_section, "open_browser", "auto"),
            trust_forwarded_headers=_require_bool(app_section, "trust_forwarded_headers", False),
            probe_token=_optional_str(app_section, "probe_token"),
        ),
        platform=PlatformConfig(
            data_dir=data_dir,
            config_dir=_optional_path(platform_section, "config_dir"),
            log_dir=_optional_path(platform_section, "log_dir"),
            forbid_network_fs=_require_bool(platform_section, "forbid_network_fs", True),
        ),
        data=_build_data(_section(raw, "data"), data_dir),
        diagnosis=_build_diagnosis(_section(raw, "diagnosis")),
        rules=RulesConfig(
            dir=_optional_path(_section(raw, "rules"), "dir") or Path("config/rules"),
            default_cooldown=_require_str(_section(raw, "rules"), "default_cooldown", "30m"),
            default_sustain_points=_require_int(
                _section(raw, "rules"), "default_sustain_points", 3
            ),
        ),
        analysis=AnalysisConfig(
            target_efficiency=_require_float(_section(raw, "analysis"), "target_efficiency", 0.92),
            annual_hours=_require_int(_section(raw, "analysis"), "annual_hours", 8760),
            electricity_price=_require_float(_section(raw, "analysis"), "electricity_price", 0.65),
            carbon_factor=_require_float(_section(raw, "analysis"), "carbon_factor", 0.785),
        ),
        logging=_build_logging(logging_section),
        auth=_build_auth(_section(raw, "auth")),
        concurrency=ConcurrencyConfig(
            write_queue_max=_require_int(_section(raw, "concurrency"), "write_queue_max", 1000),
            write_queue_timeout_ms=_require_int(
                _section(raw, "concurrency"), "write_queue_timeout_ms", 2000
            ),
            diagnosis_parallel=_require_int(_section(raw, "concurrency"), "diagnosis_parallel", 2),
        ),
    )
    issues = settings.validate()
    if issues:
        raise ConfigError(_format_issues(issues))
    return settings


def _format_issues(issues: list[ConfigIssue]) -> str:
    """把配置问题拼成一行可读文本。"""
    return "配置校验失败：" + "；".join(f"{item.field} {item.message}" for item in issues)
