"""数据分类核验适配器测试（F-DATA-04）。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from nom.adapters.data_catalog_probe import FilesystemSqliteCatalogProbe
from nom.domain.data_classification import DataCategory, StorageField, StorageRule

pytestmark = pytest.mark.unit


def _rule(category: DataCategory, scope: tuple[str, ...]) -> StorageRule:
    return StorageRule(
        category=category,
        name=category.value,
        storage_form="form",
        locator="x",
        scope=scope,
        fields=(StorageField("id", "TEXT"),),
    )


def test_time_series_reads_parquet_columns(tmp_path: Path) -> None:
    pyarrow = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    ts_dir = tmp_path / "ts"
    ts_dir.mkdir()
    table = pyarrow.table({"sensor_id": ["s1"], "quality": ["good"]})
    parquet.write_table(table, ts_dir / "PUMP.parquet")

    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=tmp_path / "nom.db")
    observations = probe.probe(_rule(DataCategory.TIME_SERIES, ("*.parquet",)))

    assert len(observations) == 1
    assert observations[0].name == "PUMP.parquet"
    assert observations[0].observed_fields == ("sensor_id", "quality")


def test_time_series_empty_dir_returns_empty(tmp_path: Path) -> None:
    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=tmp_path / "nom.db")
    assert probe.probe(_rule(DataCategory.TIME_SERIES, ("*.parquet",))) == ()


def test_structured_reads_sqlite_columns(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    connection = sqlite3.connect(db_path)
    try:
        connection.execute("CREATE TABLE users (id TEXT, created_at TEXT, updated_at TEXT)")
        connection.commit()
    finally:
        connection.close()

    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=db_path)
    observations = probe.probe(_rule(DataCategory.STRUCTURED, ("users", "missing_table")))

    assert observations[0].name == "users"
    assert observations[0].observed_fields == ("id", "created_at", "updated_at")
    assert observations[1].name == "missing_table"
    assert observations[1].observed_fields == ()


def test_structured_missing_db_returns_empty(tmp_path: Path) -> None:
    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=tmp_path / "nom.db")
    assert probe.probe(_rule(DataCategory.STRUCTURED, ("users",))) == ()


def test_structured_rejects_unsafe_table_name(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    sqlite3.connect(db_path).close()
    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=db_path)
    observations = probe.probe(_rule(DataCategory.STRUCTURED, ('users"; DROP TABLE x; --',)))
    assert observations[0].observed_fields == ()
    assert "非法" in observations[0].detail


def test_unstructured_reports_fields_when_files_exist(tmp_path: Path) -> None:
    objects_dir = tmp_path / "objects"
    objects_dir.mkdir()
    (objects_dir / "ab").mkdir()
    (objects_dir / "ab" / "cd").mkdir()
    (
        objects_dir / "ab" / "cd" / "abcdef0123456789abcdef0123456789abcdef0123456789abcdef012345"
    ).write_bytes(b"test content")

    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=tmp_path / "nom.db")
    observations = probe.probe(_rule(DataCategory.UNSTRUCTURED, ("objects",)))

    assert len(observations) == 1
    assert "sha256" in observations[0].observed_fields
    assert "mime_type" in observations[0].observed_fields
    assert "storage_path" in observations[0].observed_fields
    assert "size_bytes" in observations[0].observed_fields


def test_unstructured_reports_missing_when_dir_not_exist(tmp_path: Path) -> None:
    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=tmp_path / "nom.db")
    observations = probe.probe(_rule(DataCategory.UNSTRUCTURED, ("objects",)))
    assert observations[0].observed_fields == ()
    assert "未实现" in observations[0].detail


def test_unstructured_reports_empty_when_dir_empty(tmp_path: Path) -> None:
    (tmp_path / "objects").mkdir()
    probe = FilesystemSqliteCatalogProbe(data_dir=tmp_path, db_path=tmp_path / "nom.db")
    observations = probe.probe(_rule(DataCategory.UNSTRUCTURED, ("objects",)))
    assert observations[0].observed_fields == ()
    assert "无文件" in observations[0].detail
