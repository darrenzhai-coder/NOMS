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

from nom import __version__
from nom.adapters.config_helpers import ConfigError
from nom.adapters.config_helpers import deep_merge as _deep_merge
from nom.adapters.config_helpers import expand as _expand
from nom.adapters.config_helpers import optional_path as _optional_path
from nom.adapters.config_helpers import optional_str as _optional_str
from nom.adapters.config_helpers import read_yaml as _read_yaml
from nom.adapters.config_helpers import require_bool as _require_bool
from nom.adapters.config_helpers import require_float as _require_float
from nom.adapters.config_helpers import require_int as _require_int
from nom.adapters.config_helpers import require_str as _require_str
from nom.adapters.config_helpers import section as _section
from nom.adapters.kb_config import build_kb_config as _build_kb
from nom.adapters.llm_config import build_llm_config as _build_llm
from nom.application.config import (
    AnalysisConfig,
    AppConfig,
    AuthConfig,
    ConcurrencyConfig,
    ConfigIssue,
    DataConfig,
    DiagnosisConfig,
    ExternalSourceConfig,
    ExternalSourcesConfig,
    LoggingConfig,
    PlatformConfig,
    QualityGateConfig,
    RetentionConfig,
    RulesConfig,
    Settings,
    StorageConfig,
    TimeSourceConfig,
)
from nom.domain.config_schema import ThresholdConfig
from nom.domain.rule_registry import RuleRegistry
from nom.ports.platform import Platform

__all__ = [
    "ConfigError",
    "load_external_sources",
    "load_rules",
    "load_settings",
    "resolve_default_config",
]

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
    "storage",
    "sources",
    "performance",
    "time_source",
    "kb",
    "llm",
}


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


def _build_quality_gate(section: Mapping[str, Any]) -> QualityGateConfig:
    gate = _section(section, "quality_gate")
    return QualityGateConfig(
        range_check=_require_bool(gate, "range_check", True),
        jump_rate_limit=_require_float(gate, "jump_rate_limit", 0.25),
        flatline_points=_require_int(gate, "flatline_points", 10),
    )


def _build_data(section: Mapping[str, Any], data_dir: Path) -> DataConfig:
    retention = _section(section, "retention")
    return DataConfig(
        db_path=_expand(_require_str(section, "db_path", "${DATA_DIR}/db/nom.db"), data_dir),
        ts_dir=_expand(_require_str(section, "ts_dir", "${DATA_DIR}/ts"), data_dir),
        retention_days=_require_int(section, "retention_days", 540),
        refueling_cycle_days=_require_int(section, "refueling_cycle_days", 540),
        retention=RetentionConfig(
            time_series_days=_require_int(retention, "time_series_days", 540),
            structured_days=_require_int(retention, "structured_days", 540),
            unstructured_days=_require_int(retention, "unstructured_days", 540),
            audit_days=_require_int(retention, "audit_days", 0),
        ),
        backup_dir=_expand(_require_str(section, "backup_dir", "${DATA_DIR}/db/backups"), data_dir),
        backup_keep=_require_int(section, "backup_keep", 7),
        quality_gate=_build_quality_gate(section),
    )


def _build_time_source(section: Mapping[str, Any]) -> TimeSourceConfig:
    raw_servers = section.get("servers")
    servers: tuple[str, ...] = ()
    if isinstance(raw_servers, list):
        servers = tuple(str(item) for item in raw_servers)
    elif raw_servers not in (None, ""):
        raise ConfigError("time_source.servers 必须是列表")

    enabled = _require_bool(section, "enabled", True)
    max_offset_ms = _require_float(section, "max_offset_ms", 100.0)
    timeout_ms = _require_int(section, "timeout_ms", 500)
    return TimeSourceConfig(
        enabled=enabled,
        servers=servers,
        max_offset_ms=max_offset_ms,
        timeout_ms=timeout_ms,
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
            name=_require_str(app_section, "name", "NOMS"),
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
        storage=StorageConfig(
            max_bytes=_require_int(_section(raw, "storage"), "max_bytes", 10_737_418_240) or None,
        ),
        external_sources=_build_external_sources(_section(raw, "sources"), data_dir),
        time_source=_build_time_source(_section(raw, "time_source")),
        performance=_build_performance(_section(raw, "performance")),
        kb=_build_kb(_section(raw, "kb"), data_dir),
        llm=_build_llm(_section(raw, "llm")),
    )
    issues = settings.validate()
    if issues:
        raise ConfigError(_format_issues(issues))
    return settings


def _format_issues(issues: list[ConfigIssue]) -> str:
    """把配置问题拼成一行可读文本。"""
    return "配置校验失败：" + "；".join(f"{item.field} {item.message}" for item in issues)


def _build_external_sources(
    section: Mapping[str, Any],
    data_dir: Path,
) -> ExternalSourcesConfig:
    """解析 sources 段（F-DATA-05）。

    sources.yaml 中 sources 为列表，每个元素为一条外部数据源配置。
    ``${DATA_DIR}`` 占位符在 endpoint 中展开。
    """
    if not section:
        return ExternalSourcesConfig()

    raw_sources = section.get("sources")
    if not isinstance(raw_sources, list):
        return ExternalSourcesConfig()

    configs: list[ExternalSourceConfig] = []
    for idx, entry in enumerate(raw_sources):
        if not isinstance(entry, dict):
            raise ConfigError(f"sources[{idx}] 必须是映射")
        name = str(entry.get("name", ""))
        src_type = str(entry.get("type", ""))
        endpoint_raw = str(entry.get("endpoint", ""))
        endpoint = endpoint_raw.replace("${DATA_DIR}", str(data_dir))

        auth_raw = entry.get("auth")
        auth_token: str | None = None
        if isinstance(auth_raw, dict):
            auth_token = str(auth_raw.get("token", "")) or None
        elif isinstance(auth_raw, str):
            auth_token = auth_raw or None

        whitelist_raw = entry.get("whitelist")
        whitelist = tuple(str(x) for x in whitelist_raw) if isinstance(whitelist_raw, list) else ()

        options_raw = entry.get("options")
        if isinstance(options_raw, dict):
            options = {str(k): str(v) for k, v in options_raw.items()}
        else:
            options = {}

        configs.append(
            ExternalSourceConfig(
                name=name or f"source_{idx}",
                type=src_type,
                endpoint=endpoint,
                auth_token=auth_token,
                whitelist=whitelist,
                poll_interval_ms=_require_int(entry, "poll_interval_ms", 5000),
                quality_fallback=str(entry.get("quality_fallback", "bad")),
                timeout_seconds=_require_float(entry, "timeout_seconds", 10.0),
                options=options,
            )
        )

    return ExternalSourcesConfig(
        sources=tuple(configs),
        enabled=bool(configs),
    )


def _build_performance(section: Mapping[str, Any]) -> ThresholdConfig | None:
    """解析 performance 段（F-SYS-13）：阈值冻结前为 None。

    所有阈值字段均为可选；全为 None 时返回 None（未冻结）。
    """
    if not section:
        return None
    thresholds = _section(section, "thresholds")
    return ThresholdConfig(
        stage_ms_warning=_optional_float(thresholds, "stage_ms_warning"),
        stage_ms_critical=_optional_float(thresholds, "stage_ms_critical"),
        api_p99_ms_warning=_optional_float(thresholds, "api_p99_ms_warning"),
        api_p99_ms_critical=_optional_float(thresholds, "api_p99_ms_critical"),
        db_write_tps_warning=_optional_float(thresholds, "db_write_tps_warning"),
        db_write_tps_critical=_optional_float(thresholds, "db_write_tps_critical"),
    )


def _optional_float(section: Mapping[str, Any], key: str) -> float | None:
    value = section.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ConfigError(f"{key} 必须是数值或 null")
    return float(value)


def load_external_sources(path: Path, data_dir: Path) -> ExternalSourcesConfig:
    """从独立 YAML 文件加载外部数据源配置（F-DATA-05）。

    用于 ``config/sources.yaml`` 独立文件加载。
    ``${DATA_DIR}`` 占位符在 endpoint 中展开。

    Args:
        path: sources.yaml 文件路径
        data_dir: 数据目录（用于展开占位符）

    Raises:
        ConfigError: 文件不存在或格式非法
    """
    raw = _read_yaml(path)
    return _build_external_sources(raw, data_dir)


def load_rules(rules_dir: Path) -> RuleRegistry:
    """从规则目录加载规则注册表（F-SYS-01、C-DOM-03/05/09）。

    扫描 ``config/rules/`` 下按子目录分组的规则 YAML 文件：
    - ``cleaning/``：清洗规则
    - ``diagnosis/``：诊断规则
    - ``warning/``：预警规则

    参数:
        rules_dir: 规则目录（对应 ``rules.dir`` 配置）。

    返回:
        规则注册表；目录不存在或为空时返回空注册表。

    抛出:
        ConfigError: 任何规则文件解析失败。
    """
    from nom.adapters.rule_registry import RuleRegistryConfigError, YamlRuleRegistry

    if not rules_dir.is_absolute():
        rules_dir = rules_dir.resolve()

    try:
        return YamlRuleRegistry(rules_dir)
    except RuleRegistryConfigError as exc:
        raise ConfigError(f"规则加载失败：{exc}") from exc
