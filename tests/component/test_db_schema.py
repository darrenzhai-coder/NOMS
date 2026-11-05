"""数据库基座测试：Alterbic 基线迁移、WAL 与只读版本查询。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from nom.db.engine import connect
from nom.db.schema import current_revision, expected_head, upgrade_to_head

pytestmark = pytest.mark.component


def test_baseline_migration_creates_version_and_wal(tmp_path: Path) -> None:
    db_path = tmp_path / "db" / "nom.db"
    upgrade_to_head(db_path)

    assert db_path.is_file()
    assert current_revision(db_path) == expected_head()

    connection = sqlite3.connect(db_path)
    try:
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        connection.close()
    assert str(mode).lower() == "wal"


def test_connect_enables_wal_and_foreign_keys(tmp_path: Path) -> None:
    connection = connect(tmp_path / "nom.db")
    try:
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    finally:
        connection.close()
    assert str(mode).lower() == "wal"
    assert foreign_keys == 1


def test_current_revision_is_none_for_missing_database(tmp_path: Path) -> None:
    assert current_revision(tmp_path / "missing.db") is None
    assert not (tmp_path / "missing.db").exists()
