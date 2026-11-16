"""warning 表建表与索引的 SQLite 辅助（F-WARN-02）。

从 ``warning_sqlite.py`` 抽出以控制单文件 ≤400 行。

迁移 ``0003_operations_tables`` 也建了同名 ``warning`` 表（列名为
``fault_mode_code``/``level`` 的旧版 schema）。共享库上若列结构与本适配器
不一致，绝不能对缺失列建索引（会抛 ``no such column`` 阻断应用装配），
此处按列检测跳过并留审计日志；schema 统一登记为待确认项。
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

__all__ = ["ensure_warning_table"]

_LOGGER = logging.getLogger("nom.adapters.warning_sqlite")

_CREATE_SQL = """
    CREATE TABLE IF NOT EXISTS warning (
        id TEXT PRIMARY KEY,
        equipment_id TEXT NOT NULL,
        sensor_id TEXT NOT NULL,
        type TEXT NOT NULL,
        severity TEXT NOT NULL,
        message TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL,
        acknowledged_at TEXT,
        acknowledged_by TEXT,
        feedback TEXT,
        feedback_at TEXT,
        feedback_by TEXT
    )
"""

_REQUIRED_COLUMNS = {"equipment_id", "status", "severity"}

_INDEXES = (
    ("idx_warning_equipment", "equipment_id"),
    ("idx_warning_status", "status"),
    ("idx_warning_severity", "severity"),
)


def ensure_warning_table(db_path: Path) -> None:
    """创建 warning 表（如果不存在）并补建本适配器所需索引。"""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(_CREATE_SQL)
        columns = {row[1] for row in cursor.execute("PRAGMA table_info(warning)")}
        if columns >= _REQUIRED_COLUMNS:
            for index_name, column in _INDEXES:
                cursor.execute(f"CREATE INDEX IF NOT EXISTS {index_name} ON warning({column})")
        else:
            _LOGGER.warning(
                "warning 表列结构与适配器不一致，跳过索引创建：缺少 %s",
                sorted(_REQUIRED_COLUMNS - columns),
            )
        conn.commit()
    finally:
        conn.close()
