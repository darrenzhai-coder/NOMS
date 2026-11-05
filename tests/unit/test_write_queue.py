"""单写者写队列的测试（C-ARCH-19）。"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pytest

from nom.adapters.write_queue import SqliteWriteQueue
from nom.application.errors import AppError, ErrorCode

pytestmark = pytest.mark.unit


def _queue(db_path: Path, *, max_size: int = 10, timeout_ms: int = 500) -> SqliteWriteQueue:
    return SqliteWriteQueue(db_path, max_size=max_size, timeout_ms=timeout_ms)


def test_write_is_committed(tmp_path: Path) -> None:
    queue = _queue(tmp_path / "nom.db")
    try:
        queue.submit(lambda conn: conn.execute("CREATE TABLE t (x INTEGER)").rowcount)
        queue.submit(lambda conn: conn.execute("INSERT INTO t (x) VALUES (42)").rowcount)
    finally:
        queue.close()

    check = sqlite3.connect(tmp_path / "nom.db")
    try:
        assert check.execute("SELECT x FROM t").fetchone() == (42,)
    finally:
        check.close()


def test_operation_error_is_propagated(tmp_path: Path) -> None:
    queue = _queue(tmp_path / "nom.db")
    try:
        with pytest.raises(ValueError, match="boom"):
            queue.submit(lambda _conn: (_ for _ in ()).throw(ValueError("boom")))
    finally:
        queue.close()

    stats = queue.stats()
    assert stats.failed == 1


def test_full_queue_returns_429(tmp_path: Path) -> None:
    queue = _queue(tmp_path / "nom.db", max_size=1, timeout_ms=50)
    started = threading.Event()
    release = threading.Event()

    def _slow(_conn: sqlite3.Connection) -> int:
        started.set()
        release.wait(2)
        return 1

    def _run_slow() -> None:
        queue.submit(_slow)

    def _run_filler() -> None:
        queue.submit(lambda _conn: 2)

    slow_thread = threading.Thread(target=_run_slow)
    slow_thread.start()
    assert started.wait(1)

    filler_thread = threading.Thread(target=_run_filler)
    filler_thread.start()
    try:
        with pytest.raises(AppError) as error:
            queue.submit(lambda _conn: 3)
        assert error.value.code is ErrorCode.TOO_MANY_REQUESTS
    finally:
        release.set()
        slow_thread.join(2)
        filler_thread.join(2)
        queue.close()

    assert queue.stats().rejected == 1
