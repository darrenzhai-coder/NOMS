"""单写者写队列与背压（C-ARCH-19、AC-PERF-01）。

- 所有业务写操作经同一个工作线程、同一连接、短事务执行。
- 队列有界；满队列在超时后返回 429（``AppError(TOO_MANY_REQUESTS)``）。
- 不允许多线程各自开写事务。
"""

from __future__ import annotations

import queue
import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar, cast

from nom.application.errors import AppError, ErrorCode
from nom.db.engine import connect

__all__ = ["SqliteWriteQueue", "WriteQueueStats"]

T = TypeVar("T")

_CLOSE = object()

_Job = tuple[Callable[[sqlite3.Connection], object], Future[object]]


@dataclass(frozen=True, slots=True)
class WriteQueueStats:
    """写队列运行统计。"""

    submitted: int
    completed: int
    failed: int
    rejected: int
    depth: int


class SqliteWriteQueue:
    """单线程、有界、短事务的 SQLite 写队列。"""

    def __init__(
        self,
        db_path: Path,
        *,
        max_size: int,
        timeout_ms: int,
        connect_fn: Callable[[Path], sqlite3.Connection] = connect,
    ) -> None:
        if max_size <= 0 or timeout_ms <= 0:
            raise ValueError("max_size 与 timeout_ms 必须为正整数")
        self._db_path = db_path
        self._timeout_ms = timeout_ms
        self._connect_fn = connect_fn
        self._queue: queue.Queue[object] = queue.Queue(maxsize=max_size)
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._submitted = 0
        self._completed = 0
        self._failed = 0
        self._rejected = 0

    def start(self) -> None:
        """启动唯一的工作线程（幂等）。"""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="nom-writer", daemon=True)
            self._thread.start()

    def close(self, timeout_s: float = 5.0) -> None:
        """投递关闭哨兵并等待工作线程退出。"""
        thread = self._thread
        if thread is None:
            return
        try:
            self._queue.put(_CLOSE, timeout=timeout_s)
        except queue.Full:
            return
        thread.join(timeout=timeout_s)
        self._thread = None

    def submit(
        self,
        operation: Callable[[sqlite3.Connection], T],
        *,
        timeout_ms: int | None = None,
    ) -> T:
        """提交一个写操作并等待结果；队列满时抛 429。"""
        self.start()
        future: Future[object] = Future()
        job: _Job = (operation, future)
        wait_ms = self._timeout_ms if timeout_ms is None else timeout_ms
        try:
            self._queue.put(job, timeout=wait_ms / 1000)
        except queue.Full as exc:
            with self._lock:
                self._rejected += 1
            raise AppError(ErrorCode.TOO_MANY_REQUESTS, "写队列已满，请稍后重试") from exc
        with self._lock:
            self._submitted += 1
        return cast(T, future.result())

    def stats(self) -> WriteQueueStats:
        """返回当前统计快照。"""
        with self._lock:
            return WriteQueueStats(
                submitted=self._submitted,
                completed=self._completed,
                failed=self._failed,
                rejected=self._rejected,
                depth=self._queue.qsize(),
            )

    def _run(self) -> None:
        """工作线程主循环：独占连接，每个操作一个短事务。"""
        connection = self._connect_fn(self._db_path)
        try:
            while True:
                item = self._queue.get()
                if item is _CLOSE:
                    self._queue.task_done()
                    return
                operation, future = cast(_Job, item)
                try:
                    with connection:
                        result = operation(connection)
                except BaseException as exc:  # noqa: BLE001 - 必须回传给调用方
                    with self._lock:
                        self._failed += 1
                    future.set_exception(exc)
                else:
                    with self._lock:
                        self._completed += 1
                    future.set_result(result)
                finally:
                    self._queue.task_done()
        finally:
            connection.close()
