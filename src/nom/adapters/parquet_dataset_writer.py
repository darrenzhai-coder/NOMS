"""Parquet 数据集写入适配器（F-DATA-03、ADR-0007 §1/§5）。

本模块是唯一使用 pyarrow 的实现。产物字节确定性：

- 不写入运行时刻、主机名或绝对路径；
- JSON 使用稳定键序与紧凑分隔符，并追加单个换行；
- 同一场景、同一种子重复写入，全部文件字节一致（AC-DATA-05）。
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from nom.application.dataset_generation import to_parquet_rows
from nom.domain.dataset import QUALITY_VALUES, GeneratedDataset
from nom.domain.scenario import ScenarioSpec
from nom.ports.dataset_writer import (
    DatasetWriteResult,
    FileDigest,
    ParquetRow,
    validate_scenario_id,
)

__all__ = ["ParquetDatasetWriter"]

_GENERATOR = "nom-gen-dataset"

#: 列顺序、类型、是否必填与描述，与 ADR-0007 §1 一一对应。
_COLUMNS: tuple[tuple[str, str, bool, str], ...] = (
    ("equipment_id", "TEXT", True, "设备标识"),
    ("sensor_id", "TEXT", True, "测点标识"),
    ("metric", "TEXT", True, "监测变量（数据字典 §4.4）"),
    ("observed_at", "TEXT", True, "UTC ISO 8601，如 2026-01-01T00:00:00Z"),
    ("value", "REAL", True, "测量值"),
    ("quality", "TEXT", True, "质量位：good/suspect/bad/missing/unknown"),
    ("unit", "TEXT", False, "工程单位"),
)

_ARROW_SCHEMA = pa.schema(
    [
        pa.field(name, pa.float64() if type_name == "REAL" else pa.string(), nullable=not required)
        for name, type_name, required, _description in _COLUMNS
    ]
)


def _format_utc(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("时间必须带时区（UTC ISO 8601）")
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _digest(path: Path, rows: int) -> FileDigest:
    """计算文件摘要；``path`` 只保留文件名，避免写入绝对路径。"""
    return FileDigest(
        path=path.name,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        rows=rows,
    )


def _write_json(path: Path, payload: dict[str, object]) -> None:
    text = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    path.write_text(text + "\n", encoding="utf-8")


def _write_parquet(rows: tuple[ParquetRow, ...], path: Path) -> None:
    """按 ``ParquetRow`` 字段构造列，列顺序与 ``_COLUMNS`` 一致（M-01）。"""
    columns = {
        "equipment_id": [row.equipment_id for row in rows],
        "sensor_id": [row.sensor_id for row in rows],
        "metric": [row.metric for row in rows],
        "observed_at": [row.observed_at for row in rows],
        "value": [row.value for row in rows],
        "quality": [row.quality for row in rows],
        "unit": [row.unit for row in rows],
    }
    table = pa.Table.from_pydict(columns, schema=_ARROW_SCHEMA)
    pq.write_table(table, path, compression="snappy")


def _ensure_single_scenario(out_dir: Path, scenario_id: str) -> None:
    """首版只允许一个场景独占输出目录（M-07）。

    已存在 ``manifest.json`` 且记录的是别的 ``scenario_id`` 时拒绝覆盖；
    同场景重复写入幂等。manifest 无法解析时同样拒绝，避免静默覆盖审计产物。
    """
    manifest_path = out_dir / "manifest.json"
    if not manifest_path.is_file():
        return
    try:
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"既有 manifest.json 无法解析，拒绝覆盖：{manifest_path}: {exc}"
        ) from exc
    existing_id = existing.get("scenario_id") if isinstance(existing, dict) else None
    if existing_id != scenario_id:
        raise ValueError(
            "输出目录已包含其他场景的数据集："
            f"manifest.scenario_id={existing_id!r}，"
            f"本次 scenario_id={scenario_id!r}；"
            "首版不支持多场景共用目录，请换用空目录"
        )


def _schema_payload(schema_version: str, epoch: datetime) -> dict[str, object]:
    return {
        "schema_version": schema_version,
        "columns": [
            {
                "name": name,
                "type": type_name,
                "required": required,
                "description": description,
            }
            for name, type_name, required, description in _COLUMNS
        ],
        "generated_at": _format_utc(epoch),
        "generator": _GENERATOR,
        "quality_values": sorted(QUALITY_VALUES),
    }


def _manifest_payload(
    dataset: GeneratedDataset,
    scenario: ScenarioSpec,
    epoch: datetime,
    total_rows: int,
    files: list[FileDigest],
) -> dict[str, object]:
    observed = _format_utc(epoch)
    return {
        "seed": dataset.manifest.seed,
        "generated_at": observed,
        "scenario_id": scenario.id,
        "epoch_start": observed,
        "schema_version": dataset.manifest.version,
        "total_rows": total_rows,
        "files": [
            {"path": item.path, "sha256": item.sha256, "rows": item.rows}
            for item in files
        ],
    }


class ParquetDatasetWriter:
    """``DatasetWriter`` 的 pyarrow 实现。"""

    __slots__ = ("_schema_version",)

    def __init__(self, schema_version: str = "1.0.0") -> None:
        if not schema_version:
            raise ValueError("schema_version 不能为空")
        self._schema_version = schema_version

    def write(
        self,
        dataset: GeneratedDataset,
        scenario: ScenarioSpec,
        out_dir: Path,
    ) -> DatasetWriteResult:
        """把数据集写入 ``out_dir``；已存在同名产物时幂等覆盖，不追加行。"""
        validate_scenario_id(scenario.id)
        if dataset.manifest.version != self._schema_version:
            raise ValueError(
                f"数据集 schema_version({dataset.manifest.version}) "
                f"与写入器({self._schema_version})不一致"
            )
        out_dir.mkdir(parents=True, exist_ok=True)
        _ensure_single_scenario(out_dir, scenario.id)
        epoch = dataset.manifest.generated_at
        rows = to_parquet_rows(dataset, scenario, epoch)

        parquet_path = out_dir / f"{scenario.id}.parquet"
        _write_parquet(rows, parquet_path)

        schema_path = out_dir / "schema.json"
        _write_json(
            schema_path,
            _schema_payload(self._schema_version, epoch),
        )

        files = sorted(
            (_digest(parquet_path, len(rows)), _digest(schema_path, 0)),
            key=lambda item: item.path,
        )
        _write_json(
            out_dir / "manifest.json",
            _manifest_payload(dataset, scenario, epoch, len(rows), files),
        )
        return DatasetWriteResult(files=tuple(files), total_rows=len(rows))