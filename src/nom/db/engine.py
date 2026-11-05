"""SQLite 连接与 PRAGMA 配置（C-DATA-08/09/11）。

WAL、``busy_timeout``、``foreign_keys`` 必须由代码显式设置，不能依赖默认值。
本模块只在真正启动或执行备份时调用；``--check`` 使用 ``mode=ro`` 只读连接。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, event

__all__ = ["BUSY_TIMEOUT_MS", "apply_pragmas", "connect", "create_engine_for"]

BUSY_TIMEOUT_MS = 5000

_PRAGMAS: tuple[str, ...] = (
    "PRAGMA journal_mode=WAL",
    "PRAGMA synchronous=NORMAL",
    "PRAGMA foreign_keys=ON",
    f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}",
)


def apply_pragmas(connection: sqlite3.Connection) -> None:
    """在给定连接上应用统一 PRAGMA。"""
    for statement in _PRAGMAS:
        connection.execute(statement)


def connect(db_path: Path) -> sqlite3.Connection:
    """以读写模式打开数据库并应用 PRAGMA（目录不存在时创建）。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=BUSY_TIMEOUT_MS / 1000, check_same_thread=False)
    apply_pragmas(connection)
    return connection


def connect_readonly(db_path: Path) -> sqlite3.Connection:
    """以只读模式打开数据库，禁止任何写入（供诊断与自检使用）。"""
    uri = f"file:{db_path.as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=BUSY_TIMEOUT_MS / 1000)


def create_engine_for(db_path: Path) -> Engine:
    """创建 SQLAlchemy 引擎，并在每个连接上应用 PRAGMA。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite+pysqlite:///{db_path.as_posix()}",
        connect_args={"timeout": BUSY_TIMEOUT_MS / 1000, "check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: sqlite3.Connection, _record: object) -> None:
        apply_pragmas(dbapi_connection)

    return engine
