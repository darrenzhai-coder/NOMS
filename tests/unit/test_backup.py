"""备份框架的测试（Q-05：在线备份 API + 保留策略）。"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nom.db.backup import backup_name, create_backup, list_backups, prune

pytestmark = pytest.mark.unit


def _make_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE t (x INTEGER)")
    connection.execute("INSERT INTO t (x) VALUES (7)")
    connection.commit()
    connection.close()


def test_backup_name_is_ascii_timestamp() -> None:
    moment = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert backup_name(moment) == "nom-20260102T030405Z.db"


def test_backup_copies_content(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    _make_db(db_path)
    moment = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

    target = create_backup(db_path, tmp_path / "backups", 7, moment)
    assert target.name == "nom-20260102T030405Z.db"

    copy = sqlite3.connect(target)
    try:
        assert copy.execute("SELECT x FROM t").fetchone() == (7,)
    finally:
        copy.close()


def test_backup_requires_existing_database(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        create_backup(tmp_path / "missing.db", tmp_path / "backups", 7, datetime.now(UTC))


def test_prune_keeps_newest_files(tmp_path: Path) -> None:
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    for day in (1, 2, 3):
        (backup_dir / f"nom-2026010{day}T000000Z.db").write_bytes(b"x")

    removed = prune(backup_dir, 2)
    assert [path.name for path in removed] == ["nom-20260101T000000Z.db"]
    assert len(list_backups(backup_dir)) == 2


def test_prune_rejects_non_positive_keep(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        prune(tmp_path, 0)
