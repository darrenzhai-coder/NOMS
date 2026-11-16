"""审计领域与适配器单元测试（F-SYS-09、AC-SYS-07、ADR-0015）。

覆盖：哈希链校验、篡改检测、追加、DELETE/UPDATE 被拒、队列满 429。
"""

from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.write_queue import SqliteWriteQueue
from nom.application.audit_service import AuditService
from nom.application.errors import AppError, ErrorCode
from nom.db.audit_archive import export_audit_segment, import_audit_segment
from nom.db.backup import create_backup_with_manifest, restore_from
from nom.db.schema import upgrade_to_head
from nom.domain.audit import (
    GENESIS_HASH,
    AuditAction,
    AuditEntry,
    AuditRecord,
    AuditResult,
    compute_chain_hash,
    verify_chain,
)

pytestmark = pytest.mark.unit


class _FixedClock:
    """固定时钟，保证断言可重放。"""

    def now_utc(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)


def _make_entries(count: int = 3) -> list[AuditEntry]:
    """构造一条合法哈希链。"""
    entries: list[AuditEntry] = []
    previous = GENESIS_HASH
    for index in range(count):
        fields = {
            "ts": f"2026-01-01T00:00:0{index}Z",
            "actor": "admin",
            "role": "admin",
            "action": "auth_login_success",
            "target_type": "user",
            "target_id": "u1",
            "result": "success",
            "request_id": f"req-{index}",
            "detail_json": "{}",
        }
        digest = compute_chain_hash(previous, fields)
        entries.append(
            AuditEntry(
                id=index + 1,
                prev_hash=previous,
                hash=digest,
                **fields,
            )
        )
        previous = digest
    return entries


def _record() -> AuditRecord:
    return AuditRecord(
        ts="2026-01-01T00:00:00+00:00",
        actor="admin",
        role="admin",
        action=AuditAction.AUTH_LOGIN_SUCCESS.value,
        target_type="user",
        target_id="u1",
        result=AuditResult.SUCCESS.value,
        request_id="req",
        detail_json="{}",
    )


# ---------------------------------------------------------------------------
# 领域哈希链
# ---------------------------------------------------------------------------


def test_verify_chain_accepts_valid_chain() -> None:
    assert verify_chain(_make_entries()) is True


def test_verify_chain_detects_tampered_middle_record() -> None:
    entries = _make_entries()
    tampered = replace(entries[1], detail_json='{"tampered":true}')
    assert verify_chain([entries[0], tampered, entries[2]]) is False


def test_verify_chain_detects_broken_prev_hash() -> None:
    entries = _make_entries()
    broken = replace(entries[2], prev_hash=GENESIS_HASH)
    assert verify_chain([entries[0], entries[1], broken]) is False


def test_verify_chain_detects_deleted_record() -> None:
    entries = _make_entries()
    assert verify_chain([entries[0], entries[2]]) is False


# ---------------------------------------------------------------------------
# 适配器：追加与链校验
# ---------------------------------------------------------------------------


def test_repository_appends_and_verifies(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    queue = SqliteWriteQueue(db_path, max_size=8, timeout_ms=1000)
    repository = SqliteAuditRepository(db_path, submit=queue.submit)
    service = AuditService(writer=repository, clock=_FixedClock())
    try:
        for index in range(3):
            service.record(
                action=AuditAction.AUTH_LOGIN_SUCCESS,
                actor="admin",
                role="admin",
                target_type="user",
                target_id=f"u{index}",
                request_id=f"req-{index}",
            )
        entries = repository.list_entries()
        assert len(entries) == 3
        assert entries[0].prev_hash == GENESIS_HASH
        assert repository.verify_chain() is True
    finally:
        queue.close()


def test_delete_is_rejected(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    queue = SqliteWriteQueue(db_path, max_size=8, timeout_ms=1000)
    repository = SqliteAuditRepository(db_path, submit=queue.submit)
    service = AuditService(writer=repository, clock=_FixedClock())
    try:
        service.record(action=AuditAction.AUTH_LOGOUT, actor="admin", role="admin")
    finally:
        queue.close()

    connection = sqlite3.connect(db_path)
    try:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            connection.execute("DELETE FROM audit_log")
    finally:
        connection.close()


def test_update_is_rejected(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    queue = SqliteWriteQueue(db_path, max_size=8, timeout_ms=1000)
    repository = SqliteAuditRepository(db_path, submit=queue.submit)
    service = AuditService(writer=repository, clock=_FixedClock())
    try:
        service.record(action=AuditAction.AUTH_LOGOUT, actor="admin", role="admin")
    finally:
        queue.close()

    connection = sqlite3.connect(db_path)
    try:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            connection.execute("UPDATE audit_log SET detail_json = '{\"x\":1}'")
    finally:
        connection.close()


def test_triggers_exist_after_migration(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    connection = sqlite3.connect(db_path)
    try:
        names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='audit_log'"
            )
        }
    finally:
        connection.close()
    assert {"trg_audit_log_no_delete", "trg_audit_log_no_update"} <= names


def test_repository_returns_empty_before_migration(tmp_path: Path) -> None:
    repository = SqliteAuditRepository(tmp_path / "missing.db", submit=lambda op: None)
    assert list(repository.list_entries()) == []
    assert repository.verify_chain() is True


# ---------------------------------------------------------------------------
# 队列满
# ---------------------------------------------------------------------------


def test_full_write_queue_returns_429(tmp_path: Path) -> None:
    queue = SqliteWriteQueue(tmp_path / "q.db", max_size=1, timeout_ms=1)
    release = threading.Event()
    started = threading.Event()

    def _slow(_connection: sqlite3.Connection) -> int:
        started.set()
        release.wait(5)
        return 0

    first = threading.Thread(target=queue.submit, args=(_slow,))
    first.start()
    assert started.wait(2)

    second = threading.Thread(target=queue.submit, args=(lambda _c: 0,))
    second.start()
    time.sleep(0.05)

    try:
        with pytest.raises(AppError) as exc_info:
            queue.submit(lambda _c: 0)
        assert exc_info.value.code == ErrorCode.TOO_MANY_REQUESTS
    finally:
        release.set()
        first.join(5)
        second.join(5)
        queue.close()


class _FullWriter:
    """模拟写队列已满的审计端口。"""

    def append(self, record: AuditRecord) -> int:
        raise AppError(ErrorCode.TOO_MANY_REQUESTS, "写队列已满，请稍后重试")


def test_audit_service_propagates_queue_full() -> None:
    service = AuditService(writer=_FullWriter(), clock=_FixedClock())
    with pytest.raises(AppError) as exc_info:
        service.record(action=AuditAction.AUTH_LOGIN_SUCCESS, actor="admin", role="admin")
    assert exc_info.value.code == ErrorCode.TOO_MANY_REQUESTS


def test_record_contains_injected_request_id() -> None:
    captured: list[AuditRecord] = []

    class _Capture:
        def append(self, record: AuditRecord) -> int:
            captured.append(record)
            return 1

    service = AuditService(writer=_Capture(), clock=_FixedClock())
    service.record(
        action=AuditAction.ACCESS_DENIED,
        actor="viewer",
        role="viewer",
        target_type="route",
        target_id="/settings",
        result=AuditResult.DENIED,
        request_id="req-123",
    )
    assert captured[0].request_id == "req-123"
    assert captured[0].result == "denied"
    assert captured[0].ts.startswith("2026-01-01")


# ---------------------------------------------------------------------------
# 归档兼容与备份/恢复
# ---------------------------------------------------------------------------


def _append(db_path: Path, target_id: str) -> None:
    """经单写者队列追加一条审计记录。"""
    queue = SqliteWriteQueue(db_path, max_size=8, timeout_ms=1000)
    try:
        AuditService(
            writer=SqliteAuditRepository(db_path, submit=queue.submit),
            clock=_FixedClock(),
        ).record(
            action=AuditAction.WARNING_ACK,
            actor="admin",
            role="admin",
            target_type="warning",
            target_id=target_id,
        )
    finally:
        queue.close()


def test_export_without_table_writes_empty_file(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    sqlite3.connect(db_path).close()

    output = export_audit_segment(db_path, tmp_path / "archive", datetime.now(UTC))
    assert output.read_text(encoding="utf-8") == ""


def test_import_without_target_table_is_skipped(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    sqlite3.connect(db_path).close()
    audit_file = tmp_path / "audit.jsonl"
    audit_file.write_text('{"id": 1, "action": "x", "ts": "t"}\n', encoding="utf-8")

    assert import_audit_segment(db_path, audit_file) == 0


def test_backup_restore_merges_audit_and_keeps_chain(tmp_path: Path) -> None:
    """备份→新增审计→恢复→合并：记录不丢且链在新库内自洽。"""
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    _append(db_path, "W1")
    _append(db_path, "W2")

    backup = create_backup_with_manifest(
        db_path, tmp_path / "backups", 5, datetime(2026, 1, 1, tzinfo=UTC)
    )
    _append(db_path, "W3")

    restore_from(backup, db_path, tmp_path / "audit-archive", datetime(2026, 1, 2, tzinfo=UTC))

    repository = SqliteAuditRepository(db_path, submit=lambda op: None)
    entries = repository.list_entries()
    assert [entry.target_id for entry in entries] == ["W1", "W2", "W3"]
    assert repository.verify_chain() is True
