"""配置覆盖文件原子写入（G17、C-DATA-08）。

设置页保存的配置写入 ``local.yaml``（与 ``default.yaml`` 同目录），
遵循既有加载优先级 ``default.yaml → local.yaml → 环境变量 → CLI``。
写入顺序：先写同目录临时文件，再 ``os.replace`` 原子替换；
任何异常都不会留下半写文件，也不会改动原文件。

敏感字段（外部数据源 ``auth.token``）不从内存回写；
已有 ``local.yaml`` 中的同类字段原样保留。
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from nom.application.config import ExternalSourceConfig, Settings

__all__ = ["write_settings_override"]


def _read_existing(path: Path) -> dict[str, Any]:
    """读取现有覆盖文件；不存在或为空时返回空映射。"""
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) if text.strip() else {}
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} 的顶层必须是映射")
    return data


def _merge(base: dict[str, Any], patch: Mapping[str, Any]) -> dict[str, Any]:
    """递归合并；``patch`` 中的值覆盖 ``base``。"""
    merged = dict(base)
    for key, value in patch.items():
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, Mapping):
            merged[key] = _merge(current, value)
        else:
            merged[key] = value
    return merged


def _source_payload(
    source: ExternalSourceConfig,
    existing: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """生成单个数据源覆盖项；保留既有认证/扩展字段。"""
    payload: dict[str, Any] = dict(existing or {})
    payload.update(
        {
            "name": source.name,
            "type": source.type,
            "endpoint": source.endpoint,
            "poll_interval_ms": source.poll_interval_ms,
            "timeout_seconds": source.timeout_seconds,
            "quality_fallback": source.quality_fallback,
        }
    )
    if source.whitelist:
        payload["whitelist"] = list(source.whitelist)
    if source.options:
        payload["options"] = dict(source.options)
    return payload


def _sources_patch(settings: Settings, existing: dict[str, Any]) -> dict[str, Any] | None:
    """构造 sources 段；无数据源时不覆盖既有配置。"""
    sources = settings.external_sources.sources
    if not sources:
        return None
    old_section = existing.get("sources")
    old_sources: list[Any] = []
    if isinstance(old_section, Mapping) and isinstance(old_section.get("sources"), list):
        old_sources = old_section["sources"]
    by_name = {
        str(item.get("name")): item
        for item in old_sources
        if isinstance(item, Mapping) and item.get("name")
    }
    return {"sources": [_source_payload(source, by_name.get(source.name)) for source in sources]}


def write_settings_override(path: Path, settings: Settings) -> None:
    """把可编辑配置子集原子写入覆盖文件。"""
    existing = _read_existing(path)
    data_patch: dict[str, Any] = {
        "retention_days": settings.data.retention_days,
        "retention": {
            "time_series_days": settings.data.retention.time_series_days,
            "structured_days": settings.data.retention.structured_days,
            "unstructured_days": settings.data.retention.unstructured_days,
            "audit_days": settings.data.retention.audit_days,
        },
        "quality_gate": {
            "range_check": settings.data.quality_gate.range_check,
            "jump_rate_limit": settings.data.quality_gate.jump_rate_limit,
            "flatline_points": settings.data.quality_gate.flatline_points,
        },
    }
    diagnosis_patch: dict[str, Any] = {
        "confidence": {
            "high": settings.diagnosis.confidence_high,
            "low": settings.diagnosis.confidence_low,
        },
        "min_valid_sensors": settings.diagnosis.min_valid_sensors,
        "health_weights": {
            "anomaly": settings.diagnosis.health_weights[0],
            "fault_prob": settings.diagnosis.health_weights[1],
            "life_consumed": settings.diagnosis.health_weights[2],
            "rul_low": settings.diagnosis.health_weights[3],
        },
    }
    patch: dict[str, Any] = {"data": data_patch, "diagnosis": diagnosis_patch}
    sources_patch = _sources_patch(settings, existing)
    if sources_patch is not None:
        patch["sources"] = sources_patch

    merged = _merge(existing, patch)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_text(
            yaml.safe_dump(merged, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()
