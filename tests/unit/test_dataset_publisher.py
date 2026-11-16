"""数据集发布文件系统适配器单测（D-08）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nom.adapters.dataset_publisher import FilesystemDatasetPublisher

pytestmark = pytest.mark.unit


def _write_source(
    source: Path,
    *,
    equipment_ids: tuple[str, ...] = ("PUMP",),
    version: str = "1.0.0",
    with_schema: bool = True,
) -> None:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    source.mkdir(parents=True, exist_ok=True)
    pq.write_table(
        pa.table(
            {
                "equipment_id": list(equipment_ids),
                "sensor_id": ["S1"] * len(equipment_ids),
            }
        ),
        source / "normal_pump.parquet",
    )
    (source / "manifest.json").write_text(
        json.dumps(
            {"scenario_id": "normal_pump", "schema_version": version},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    if with_schema:
        (source / "schema.json").write_text(
            json.dumps({"schema_version": version}, ensure_ascii=False),
            encoding="utf-8",
        )


def test_publish_copies_parquet_and_schema(tmp_path: Path) -> None:
    source = tmp_path / "generated"
    target = tmp_path / "ts"
    _write_source(source)

    result = FilesystemDatasetPublisher().publish(source, target)

    assert result.scenario_id == "normal_pump"
    assert result.equipment_id == "PUMP"
    assert result.target_parquet == target / "PUMP.parquet"
    assert result.target_parquet.is_file()
    assert result.target_schema == target / "schema.json"
    assert result.target_schema.is_file()
    assert result.overwritten is False


def test_publish_rejects_existing_without_force(tmp_path: Path) -> None:
    source = tmp_path / "generated"
    target = tmp_path / "ts"
    _write_source(source)
    publisher = FilesystemDatasetPublisher()
    publisher.publish(source, target)

    with pytest.raises(FileExistsError, match="--force"):
        publisher.publish(source, target)


def test_publish_force_overwrites(tmp_path: Path) -> None:
    source = tmp_path / "generated"
    target = tmp_path / "ts"
    _write_source(source)
    publisher = FilesystemDatasetPublisher()
    publisher.publish(source, target)

    result = publisher.publish(source, target, force=True)
    assert result.overwritten is True


def test_publish_rejects_multiple_equipment_ids(tmp_path: Path) -> None:
    source = tmp_path / "generated"
    _write_source(source, equipment_ids=("PUMP", "VALVE"))

    with pytest.raises(ValueError, match="仅支持单设备"):
        FilesystemDatasetPublisher().publish(source, tmp_path / "ts")


def test_publish_rejects_future_major(tmp_path: Path) -> None:
    source = tmp_path / "generated"
    _write_source(source, version="2.0.0")

    with pytest.raises(ValueError, match="高于程序支持"):
        FilesystemDatasetPublisher().publish(source, tmp_path / "ts")


def test_publish_rejects_missing_manifest(tmp_path: Path) -> None:
    source = tmp_path / "generated"
    source.mkdir()

    with pytest.raises(FileNotFoundError, match="manifest.json"):
        FilesystemDatasetPublisher().publish(source, tmp_path / "ts")


def test_publish_rejects_schema_conflict_without_force(tmp_path: Path) -> None:
    source = tmp_path / "generated"
    target = tmp_path / "ts"
    _write_source(source)
    target.mkdir()
    (target / "schema.json").write_text('{"schema_version":"0.9.0"}', encoding="utf-8")

    with pytest.raises(FileExistsError, match="schema.json"):
        FilesystemDatasetPublisher().publish(source, target)
