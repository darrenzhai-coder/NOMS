"""Parquet 数据集写入适配器的 schema 与确定性测试（F-DATA-03、AC-DATA-05）。

使用真实 pyarrow 写入 ``tmp_path``，覆盖 schema.json 7 列、manifest 摘要、
Parquet 回读、同场景同种子两次写入的字节一致性，以及首版单场景覆盖保护。
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from nom.adapters.parquet_dataset_writer import ParquetDatasetWriter
from nom.application.dataset_generation import generate_dataset
from nom.domain.scenario import Metric, ScenarioKind, ScenarioSpec, SensorSpec
from nom.ports.dataset_writer import DatasetWriter

pytestmark = pytest.mark.unit

_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
_COLUMNS = [
    "equipment_id",
    "sensor_id",
    "metric",
    "observed_at",
    "value",
    "quality",
    "unit",
]


def _scenario(scenario_id: str = "normal_pump") -> ScenarioSpec:
    return ScenarioSpec(
        id=scenario_id,
        kind=ScenarioKind.NORMAL,
        name_zh="泵机组正常工况",
        description="单元测试用 normal 场景",
        equipment_model="PUMP",
        duration_seconds=180,
        fault_mode_code=None,
        sensors=(
            SensorSpec.from_metric(
                Metric.VIBRATION_RMS,
                sampling_interval_seconds=60,
                noise_amplitude=0.2,
                noise_seed=1001,
                baseline=2.8,
            ),
            SensorSpec.from_metric(
                Metric.TEMPERATURE,
                sampling_interval_seconds=60,
                noise_amplitude=0.5,
                noise_seed=1002,
                baseline=65.0,
            ),
        ),
        params={},
    )


def _dataset(scenario: ScenarioSpec | None = None):
    return generate_dataset(scenario or _scenario(), 42, epoch_start=_EPOCH)


def _hashes(root: Path) -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.iterdir())
        if path.is_file()
    }


def test_writer_implements_protocol() -> None:
    assert isinstance(ParquetDatasetWriter(), DatasetWriter)


def test_schema_json_has_version_and_seven_columns(tmp_path: Path) -> None:
    result = ParquetDatasetWriter().write(_dataset(), _scenario(), tmp_path)
    schema = json.loads((tmp_path / "schema.json").read_text(encoding="utf-8"))
    assert schema["schema_version"] == "1.0.0"
    assert schema["generator"] == "nom-gen-dataset"
    assert schema["quality_values"] == ["bad", "good", "missing", "suspect", "unknown"]
    assert [column["name"] for column in schema["columns"]] == _COLUMNS
    assert schema["columns"][-1]["required"] is False
    assert all(column["required"] is True for column in schema["columns"][:-1])
    assert result.total_rows == 6


def test_manifest_records_seed_and_files(tmp_path: Path) -> None:
    writer = ParquetDatasetWriter()
    result = writer.write(_dataset(), _scenario(), tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 42
    assert manifest["scenario_id"] == "normal_pump"
    assert manifest["generated_at"] == "2026-01-01T00:00:00Z"
    assert manifest["epoch_start"] == "2026-01-01T00:00:00Z"
    assert manifest["schema_version"] == "1.0.0"
    assert manifest["total_rows"] == result.total_rows == 6
    paths = [item["path"] for item in manifest["files"]]
    assert paths == sorted(paths)
    assert paths == ["normal_pump.parquet", "schema.json"]
    assert {item["sha256"] for item in manifest["files"]} == {
        item.sha256 for item in result.files
    }


def test_parquet_round_trip(tmp_path: Path) -> None:
    ParquetDatasetWriter().write(_dataset(), _scenario(), tmp_path)
    table = pq.read_table(tmp_path / "normal_pump.parquet")
    assert table.column_names == _COLUMNS
    assert table.num_rows == 6
    assert table.schema.field("value").type == pa.float64()
    assert table.schema.field("observed_at").type == pa.string()
    assert table.column("quality").to_pylist() == ["good"] * 6
    assert table.column("observed_at").to_pylist()[0] == "2026-01-01T00:00:00Z"
    assert table.column("metric").to_pylist()[0] == "vibration_rms"
    assert table.column("unit").to_pylist()[0] == "mm/s RMS"


def test_two_writes_are_byte_identical(tmp_path: Path) -> None:
    writer = ParquetDatasetWriter()
    dataset = _dataset()
    scenario = _scenario()
    first = tmp_path / "first"
    second = tmp_path / "second"
    writer.write(dataset, scenario, first)
    writer.write(dataset, scenario, second)
    hashes_first = _hashes(first)
    assert hashes_first == _hashes(second)
    assert set(hashes_first) == {"normal_pump.parquet", "schema.json", "manifest.json"}


def test_rewrite_same_dir_is_idempotent(tmp_path: Path) -> None:
    writer = ParquetDatasetWriter()
    dataset = _dataset()
    scenario = _scenario()
    writer.write(dataset, scenario, tmp_path)
    before = _hashes(tmp_path)
    writer.write(dataset, scenario, tmp_path)
    assert _hashes(tmp_path) == before


# ---------------------------------------------------------------------------
# 首版单场景约束（M-05/M-07）
# ---------------------------------------------------------------------------

def test_writer_rejects_foreign_scenario_in_same_dir(tmp_path: Path) -> None:
    writer = ParquetDatasetWriter()
    writer.write(_dataset(), _scenario("normal_pump"), tmp_path)
    other = _scenario("normal_valve")
    with pytest.raises(ValueError, match="其他场景") as exc_info:
        writer.write(_dataset(other), other, tmp_path)
    message = str(exc_info.value)
    assert "normal_pump" in message
    assert "normal_valve" in message


def test_writer_rejects_corrupted_manifest(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="无法解析"):
        ParquetDatasetWriter().write(_dataset(), _scenario(), tmp_path)


@pytest.mark.parametrize("scenario_id", ["Bad/Id", "", "UPPER", "a" * 65])
def test_writer_rejects_invalid_scenario_id(tmp_path: Path, scenario_id: str) -> None:
    # 应用层已校验 id，这里直接用合法数据集 + 非法场景验证写入器自身防线。
    dataset = _dataset()
    bad_scenario = _scenario(scenario_id)
    with pytest.raises(ValueError, match="scenario.id"):
        ParquetDatasetWriter().write(dataset, bad_scenario, tmp_path)