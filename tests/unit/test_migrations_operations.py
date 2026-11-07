"""G22 迁移验收：五张业务表必须真实创建且带时间戳。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from nom.db.schema import upgrade_to_head

OPERATIONS_TABLES = ("diagnosis", "feature_set", "warning", "data_quality", "report")


def _columns(db_path: Path, table: str) -> set[str]:
    connection = sqlite3.connect(db_path)
    try:
        return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
    finally:
        connection.close()


def test_upgrade_creates_operations_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)

    connection = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    finally:
        connection.close()

    for table in OPERATIONS_TABLES:
        assert table in tables, f"迁移未创建表 {table}"
        columns = _columns(db_path, table)
        assert {"id", "created_at", "updated_at"} <= columns


def test_upgrade_keeps_existing_columns(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)

    assert {"equipment_id", "observed_at", "status", "confidence"} <= _columns(db_path, "diagnosis")
    assert {"equipment_id", "sensor_id", "observed_at", "grade"} <= _columns(
        db_path, "data_quality"
    )
    assert {"title", "period_start", "period_end", "content"} <= _columns(db_path, "report")


def test_warning_upsert_works_on_migrated_schema(tmp_path: Path) -> None:
    """迁移后的 warning 表必须支持仓储的 UPSERT 列组合。"""
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)

    connection = sqlite3.connect(db_path)
    try:
        connection.execute(
            """
            INSERT INTO warning (id, equipment_id, fault_mode_code, level, type, status,
                                 value, threshold, first_seen_at, last_seen_at, count,
                                 created_at, updated_at)
            VALUES ('W1', 'e1', 'F1', 'major', 'rule_trigger', 'active',
                    1.0, 0.8, '2026-01-01T00:00:00', '2026-01-01T00:00:00', 1,
                    '2026-01-01T00:00:00', '2026-01-01T00:00:00')
            ON CONFLICT(id) DO UPDATE SET count=excluded.count, updated_at=excluded.updated_at
            """
        )
        connection.commit()
        assert connection.execute("SELECT count FROM warning").fetchone() == (1,)
    finally:
        connection.close()
