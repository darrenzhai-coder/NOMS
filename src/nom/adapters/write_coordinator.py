"""写协调器适配器（C-ARCH-19、AC-PERF-01）。

全量业务写收口到单队列 + 并发压测。
"""

from __future__ import annotations

import queue
import sqlite3
import threading
from collections.abc import Callable

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TypeVar, cast

from nom.adapters.write_queue import SqliteWriteQueue, WriteQueueStats
from nom.application.errors import AppError, ErrorCode
from nom.ports.clock import Clock

__all__ = [
    "WriteCoordinator",
    "create_write_coordinator",
]

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class WriteHealth:
    """写协调器健康状态。"""

    pending: int
    queue_size: int
    queue_max: int
    submitted: int
    completed: int
    failed: int
    rejected: int


class WriteCoordinator:
    """写协调器（统一收口所有业务写）。

    所有业务写经同一个进程内写队列、短事务（C-ARCH-19）。
    """

    __slots__ = ("_queue", "_db_path", "_clock")

    def __init__(
        self,
        write_queue: SqliteWriteQueue,
        db_path: Path,
        clock: Clock,
    ) -> None:
        self._queue = write_queue
        self._db_path = db_path
        self._clock = clock

    def submit_write(
        self,
        table: str,
        columns: tuple[str, ...],
        values: tuple[object, ...],
        unique_keys: tuple[str, ...] = (),
    ) -> object:
        """提交写任务到队列。

        队列满时捕获 QueueFullError，返回 429。
        写失败时返回 503。
        """
        def _op(conn: sqlite3.Connection) -> object:
            cursor = conn.cursor()
            placeholders = ",".join("?" for _ in values)
            cols = ",".join(columns)
            if unique_keys:
                # UPSERT
                update_set = ",".join(f"{k}=excluded.{k}" for k in unique_keys)
                sql = f"""
                    INSERT INTO {table} ({cols}) VALUES ({placeholders})
                    ON CONFLICT({','.join(unique_keys)}) DO UPDATE SET {update_set}
                """
            else:
                sql = f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"
            cursor.execute(sql, values)
            return cursor.lastrowid

        try:
            result = self._queue.submit(_op)
            return result
        except AppError as exc:
            if exc.code == ErrorCode.TOO_MANY_REQUESTS:
                raise
            raise AppError(
                ErrorCode.UNAVAILABLE,
                f"写操作失败: {exc.message}",
            ) from exc

    def bulk_write(
        self,
        operations: tuple[tuple[str, tuple[str, ...], tuple[object, ...]], ...],
    ) -> tuple[object, ...]:
        """批量写（事务内执行）。"""

        def _op(conn: sqlite3.Connection) -> tuple[object, ...]:
            cursor = conn.cursor()
            results = []
            for table, columns, values in operations:
                placeholders = ",".join("?" for _ in values)
                cols = ",".join(columns)
                sql = f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"
                cursor.execute(sql, values)
                results.append(cursor.lastrowid)
            return tuple(results)

        try:
            future = self._queue.submit(_op)
            return (future,)
        except AppError as exc:
            if exc.code == ErrorCode.TOO_MANY_REQUESTS:
                raise
            raise AppError(
                ErrorCode.UNAVAILABLE,
                f"批量写失败: {exc.message}",
            ) from exc

    def health(self) -> WriteHealth:
        """队列健康状态。"""
        stats = self._queue.stats()
        return WriteHealth(
            pending=stats.depth,
            queue_size=stats.depth,
            queue_max=self._queue._queue.maxsize if hasattr(self._queue._queue, 'maxsize') else 1000,
            submitted=stats.submitted,
            completed=stats.completed,
            failed=stats.failed,
            rejected=stats.rejected,
        )

    def close(self) -> None:
        """关闭队列。"""
        self._queue.close()


def create_write_coordinator(
    db_path: Path,
    clock: Clock,
    max_queue_size: int = 1000,
    timeout_ms: int = 2000,
) -> WriteCoordinator:
    """创建写协调器。"""
    queue = SqliteWriteQueue(
        db_path=db_path,
        max_size=max_queue_size,
        timeout_ms=timeout_ms,
    )
    return WriteCoordinator(queue, db_path, clock)