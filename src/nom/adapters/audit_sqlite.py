"""SQLite 审计仓储（实现 ``nom.ports.audit``，F-SYS-09、ADR-0015）。

写入必须经调用方注入的单写者提交函数（``SqliteWriteQueue.submit``），
链字段在同一事务内计算；本类不提供 UPDATE/DELETE 接口。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypeVar, cast

from nom.db.engine import connect_readonly
from nom.domain.audit import (
    GENESIS_HASH,
    AuditEntry,
    AuditRecord,
    compute_chain_hash,
    verify_chain,
)
from nom.ports.audit import AuditFilter

__all__ = ["SqliteAuditRepository"]

T = TypeVar("T")

_SUBMIT = Callable[[Callable[[sqlite3.Connection], T]], T]

_COLUMNS = (
    "id, ts, actor, role, action, target_type, target_id, result, "
    "request_id, detail_json, prev_hash, hash"
)

_INSERT = (
    "INSERT INTO audit_log "
    "(ts, actor, role, action, target_type, target_id, result, request_id, "
    " detail_json, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def _to_entry(row: tuple[object, ...]) -> AuditEntry:
    """把数据库行转换为 ``AuditEntry``。"""
    return AuditEntry(
        id=int(row[0]),
        ts=str(row[1]),
        actor=str(row[2]),
        role=str(row[3]),
        action=str(row[4]),
        target_type=str(row[5]),
        target_id=str(row[6]),
        result=str(row[7]),
        request_id=str(row[8]),
        detail_json=str(row[9]),
        prev_hash=str(row[10]),
        hash=str(row[11]),
    )


class SqliteAuditRepository:
    """审计表读写（append-only）。"""

    __slots__ = ("_db_path", "_submit")

    def __init__(self, db_path: Path, *, submit: _SUBMIT) -> None:
        self._db_path = db_path
        self._submit = submit

    # -- 写入 ----------------------------------------------------------
    def append(self, record: AuditRecord) -> int:
        """提交一条审计记录并返回自增 id（经单写者队列）。"""
        return self._submit(lambda connection: self._append(connection, record))

    @staticmethod
    def _append(connection: sqlite3.Connection, record: AuditRecord) -> int:
        row = connection.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = str(row[0]) if row else GENESIS_HASH
        fields = {
            "ts": record.ts,
            "actor": record.actor,
            "role": record.role,
            "action": record.action,
            "target_type": record.target_type,
            "target_id": record.target_id,
            "result": record.result,
            "request_id": record.request_id,
            "detail_json": record.detail_json,
        }
        digest = compute_chain_hash(prev_hash, fields)
        cursor = connection.execute(
            _INSERT,
            (
                record.ts,
                record.actor,
                record.role,
                record.action,
                record.target_type,
                record.target_id,
                record.result,
                record.request_id,
                record.detail_json,
                prev_hash,
                digest,
            ),
        )
        return int(cast(int, cursor.lastrowid))

    # -- 读取 ----------------------------------------------------------
    def list_entries(self, limit: int = 1000) -> Sequence[AuditEntry]:
        """按 id 升序返回最近的 ``limit`` 条记录。"""
        if limit <= 0 or not self._db_path.is_file():
            return ()
        connection = connect_readonly(self._db_path)
        try:
            rows = connection.execute(
                f"SELECT {_COLUMNS} FROM audit_log ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        finally:
            connection.close()
        return tuple(_to_entry(tuple(row)) for row in rows)

    def query(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        filters: AuditFilter | None = None,
    ) -> tuple[Sequence[AuditEntry], int]:
        """按过滤条件分页查询（id 倒序），返回 ``(当前页, 命中总数)``。"""
        if not self._db_path.is_file():
            return (), 0
        safe_page = max(1, int(page))
        safe_size = max(1, min(int(page_size), 200))
        clauses: list[str] = []
        params: list[object] = []
        if filters is not None:
            if filters.start_ts:
                clauses.append("ts >= ?")
                params.append(filters.start_ts)
            if filters.end_ts:
                clauses.append("ts <= ?")
                params.append(filters.end_ts)
            if filters.actor:
                clauses.append("actor = ?")
                params.append(filters.actor)
            if filters.action:
                clauses.append("action = ?")
                params.append(filters.action)
            if filters.result:
                clauses.append("result = ?")
                params.append(filters.result)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""

        connection = connect_readonly(self._db_path)
        try:
            total_row = connection.execute(
                f"SELECT COUNT(*) FROM audit_log{where}", tuple(params)
            ).fetchone()
            total = int(total_row[0]) if total_row else 0
            rows = connection.execute(
                f"SELECT {_COLUMNS} FROM audit_log{where} ORDER BY id DESC LIMIT ? OFFSET ?",
                (*params, safe_size, (safe_page - 1) * safe_size),
            ).fetchall()
        finally:
            connection.close()
        return tuple(_to_entry(tuple(row)) for row in rows), total

    def get_entry(self, entry_id: int) -> AuditEntry | None:
        """按 id 返回单条审计记录；不存在时返回 ``None``。"""
        if not self._db_path.is_file():
            return None
        connection = connect_readonly(self._db_path)
        try:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM audit_log WHERE id = ?",
                (int(entry_id),),
            ).fetchone()
        finally:
            connection.close()
        return _to_entry(tuple(row)) if row else None

    def verify_chain(self) -> bool:
        """读取全部记录并校验哈希链（只读连接，不产生写锁）。"""
        if not self._db_path.is_file():
            return True
        connection = connect_readonly(self._db_path)
        try:
            rows = connection.execute(
                f"SELECT {_COLUMNS} FROM audit_log ORDER BY id ASC"
            ).fetchall()
        finally:
            connection.close()
        return verify_chain(tuple(_to_entry(tuple(row)) for row in rows))
