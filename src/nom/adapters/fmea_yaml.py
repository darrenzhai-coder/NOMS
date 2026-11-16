"""适配器：加载 FMEA YAML 文件（F-FMEA-01、C-DOM-03/05/09）。

配置是 FMEA 条目唯一来源。本模块扫描 ``config/fmea/*.yaml`` 目录下
所有文件，解析为 ``FmeaEntry`` 值对象。

未知键、类型错误、缺字段、悬空关联一律失败，避免拼写错误被静默忽略。
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from nom.domain.fmea import (
    FmeaConfigError,
    FmeaEntry,
    FmeaRepository,
    FmeaStatus,
    SensorMapping,
)

__all__ = ["YamlFmeaRepository", "load_fmea_entries"]

_TOP_KEYS = {"fmea", "entries"}
_ENTRY_KEYS = {
    "code",
    "equipment_type",
    "failure_mode",
    "failure_cause",
    "failure_effect",
    "detection_method",
    "sensor_mapping",
    "severity",
    "occurrence",
    "detection",
    "status",
    "version",
    "fault_mode_codes",
    "updated_at",
}
_SENSOR_KEYS = {"metric", "unit", "sampling_seconds", "range_min", "range_max", "description"}


def _expect_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise FmeaConfigError(f"{where} 必须是映射")
    return value


def _expect_keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise FmeaConfigError(f"{where} 含未知键：{', '.join(sorted(unknown))}")


def _expect_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FmeaConfigError(f"{where} 必须是非空字符串")
    return value.strip()


def _expect_int(value: Any, where: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise FmeaConfigError(f"{where} 必须是整数") from exc


def _expect_float(value: Any, where: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise FmeaConfigError(f"{where} 必须是数值") from exc


def _parse_status(value: Any, where: str) -> FmeaStatus:
    s = _expect_str(value, where)
    try:
        return FmeaStatus(s)
    except ValueError as exc:
        allowed = ", ".join(st.value for st in FmeaStatus)
        raise FmeaConfigError(f"{where}={s!r} 非法；允许值：{allowed}") from exc


def _parse_sensor_mapping(raw: Any, where: str) -> SensorMapping:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _SENSOR_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    unit = _expect_str(item.get("unit"), f"{where}.unit")
    sampling_seconds = _expect_int(item.get("sampling_seconds"), f"{where}.sampling_seconds")
    range_min = _expect_float(item.get("range_min"), f"{where}.range_min")
    range_max = _expect_float(item.get("range_max"), f"{where}.range_max")

    if sampling_seconds <= 0:
        raise FmeaConfigError(f"{where}.sampling_seconds 必须 > 0")
    if range_min >= range_max:
        raise FmeaConfigError(f"{where}.range_min 必须 < range_max")

    description = item.get("description", "")
    if description is not None:
        description = str(description)

    return SensorMapping(
        metric=metric,
        unit=unit,
        sampling_seconds=sampling_seconds,
        range_min=range_min,
        range_max=range_max,
        description=description,
    )


def _content_sha256(entry: dict[str, Any]) -> str:
    """计算条目内容的 SHA-256（用于版本链，C-DATA-02）。"""
    canonical = yaml.safe_dump(entry, sort_keys=True, allow_unicode=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_entry(raw: Any, where: str) -> FmeaEntry:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _ENTRY_KEYS, where)

    code = _expect_str(item.get("code"), f"{where}.code")
    equipment_type = _expect_str(item.get("equipment_type"), f"{where}.equipment_type")
    failure_mode = _expect_str(item.get("failure_mode"), f"{where}.failure_mode")
    failure_cause = _expect_str(item.get("failure_cause"), f"{where}.failure_cause")
    failure_effect = _expect_str(item.get("failure_effect"), f"{where}.failure_effect")
    detection_method = _expect_str(item.get("detection_method"), f"{where}.detection_method")
    status = _parse_status(item.get("status"), f"{where}.status")

    severity = _expect_int(item.get("severity"), f"{where}.severity")
    occurrence = _expect_int(item.get("occurrence"), f"{where}.occurrence")
    detection = _expect_int(item.get("detection"), f"{where}.detection")

    if not 1 <= severity <= 10:
        raise FmeaConfigError(f"{where}.severity 必须在 1..10")
    if not 1 <= occurrence <= 10:
        raise FmeaConfigError(f"{where}.occurrence 必须在 1..10")
    if not 1 <= detection <= 10:
        raise FmeaConfigError(f"{where}.detection 必须在 1..10")

    sensor_raw = item.get("sensor_mapping")
    if not isinstance(sensor_raw, list):
        raise FmeaConfigError(f"{where}.sensor_mapping 必须是列表")
    sensors = tuple(
        _parse_sensor_mapping(s, f"{where}.sensor_mapping[{i}]") for i, s in enumerate(sensor_raw)
    )

    fault_mode_codes: tuple[str, ...] = ()
    if "fault_mode_codes" in item and item["fault_mode_codes"] is not None:
        raw_codes = item["fault_mode_codes"]
        if not isinstance(raw_codes, list):
            raise FmeaConfigError(f"{where}.fault_mode_codes 必须是列表")
        fault_mode_codes = tuple(
            _expect_str(c, f"{where}.fault_mode_codes[{i}]") for i, c in enumerate(raw_codes)
        )

    version = item.get("version", "1.0.0")
    if version is not None:
        version = str(version)
    else:
        version = "1.0.0"

    updated_at = None
    if "updated_at" in item and item["updated_at"] is not None:
        try:
            updated_at = datetime.fromisoformat(
                _expect_str(item["updated_at"], f"{where}.updated_at")
            )
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=UTC)
        except ValueError as exc:
            raise FmeaConfigError(f"{where}.updated_at 必须是 ISO 8601 格式") from exc

    entry_dict = dict(item)
    entry_dict["sensor_mapping"] = [
        {
            "metric": s.metric,
            "unit": s.unit,
            "sampling_seconds": s.sampling_seconds,
            "range_min": s.range_min,
            "range_max": s.range_max,
            "description": s.description,
        }
        for s in sensors
    ]

    try:
        return FmeaEntry(
            code=code,
            equipment_type=equipment_type,
            failure_mode=failure_mode,
            failure_cause=failure_cause,
            failure_effect=failure_effect,
            detection_method=detection_method,
            sensor_mapping=sensors,
            severity=severity,
            occurrence=occurrence,
            detection=detection,
            status=status,
            content_sha256=_content_sha256(entry_dict),
            version=version,
            fault_mode_codes=fault_mode_codes,
            updated_at=updated_at,
        )
    except ValueError as exc:
        raise FmeaConfigError(f"{where}: {exc}") from exc


def _load_yaml_file(path: Path) -> list[dict[str, Any]]:
    """加载单个 YAML 文件，返回条目列表。"""
    if not path.is_file():
        raise FmeaConfigError(f"FMEA 文件不存在：{path}")

    text = path.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise FmeaConfigError(f"FMEA 文件 YAML 解析失败 {path}: {exc}") from exc

    if raw is None:
        return []

    root = _expect_mapping(raw, f"根节点 ({path.name})")
    _expect_keys(root, _TOP_KEYS, f"根节点 ({path.name})")

    entries_raw = root.get("entries") or root.get("fmea")
    if isinstance(entries_raw, dict):
        items = entries_raw.get("items")
        if not isinstance(items, list):
            raise FmeaConfigError(f"entries.items 必须是列表 ({path.name})")
        return items
    if isinstance(entries_raw, list):
        return entries_raw
    raise FmeaConfigError(f"entries 必须是列表或映射 ({path.name})")


class YamlFmeaRepository(FmeaRepository):
    """YAML 文件实现的 FMEA 仓储（只读）。"""

    def __init__(self, entries: tuple[FmeaEntry, ...]) -> None:
        self._entries = entries
        self._by_code: dict[str, FmeaEntry] = {e.code: e for e in entries}

    def get_by_code(self, code: str) -> FmeaEntry | None:
        return self._by_code.get(code)

    def get_by_equipment_type(self, equipment_type: str) -> tuple[FmeaEntry, ...]:
        return tuple(
            e for e in self._entries if e.equipment_type == equipment_type and e.is_approved()
        )

    def get_all_approved(self) -> tuple[FmeaEntry, ...]:
        return tuple(e for e in self._entries if e.is_approved())

    def get_all_draft(self) -> tuple[FmeaEntry, ...]:
        return tuple(e for e in self._entries if e.status == FmeaStatus.DRAFT)

    def size(self) -> int:
        return len(self._entries)


def load_fmea_entries(fmea_dir: Path) -> YamlFmeaRepository:
    """扫描目录并加载所有 FMEA YAML 文件。

    参数：
        fmea_dir: FMEA 配置目录（对应 ``config/fmea``）。

    返回：
        合并后的 ``YamlFmeaRepository``；目录不存在或为空时返回空仓储。

    抛出：
        FmeaConfigError: 任何文件解析失败。
    """
    if not fmea_dir.is_dir():
        return YamlFmeaRepository(())

    yaml_files = sorted(
        (p for p in fmea_dir.glob("*.yaml") if p.is_file()),
        key=lambda p: p.name.lower(),
    )
    yaml_files += sorted(
        (p for p in fmea_dir.glob("*.yml") if p.is_file()),
        key=lambda p: p.name.lower(),
    )

    all_entries: list[FmeaEntry] = []
    seen_codes: dict[str, str] = {}

    for yaml_file in yaml_files:
        entries_raw = _load_yaml_file(yaml_file)
        for idx, raw in enumerate(entries_raw):
            where = f"{yaml_file.name}[{idx}]"
            entry = _parse_entry(raw, where)
            if entry.code in seen_codes:
                raise FmeaConfigError(
                    f"FMEA 条目 code={entry.code!r} 重复：{seen_codes[entry.code]} 与 {where}"
                )
            seen_codes[entry.code] = where
            all_entries.append(entry)

    return YamlFmeaRepository(tuple(all_entries))
