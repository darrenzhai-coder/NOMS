"""保留清理命令的执行协调（ADR-0018）。

``nom --cleanup`` 的装配与实际执行集中在此，避免继续膨胀 ``bootstrap.py``。
清理是写操作；``--check`` 不得调用本模块。
"""

from __future__ import annotations

import json
import logging

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.clock_system import SystemClock
from nom.adapters.retention_sqlite import SqliteRetentionRepository
from nom.adapters.write_queue import SqliteWriteQueue
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.retention_service import RetentionService

__all__ = ["run_retention_cleanup"]

_LOGGER = logging.getLogger("nom.retention_cli")


def run_retention_cleanup(settings: Settings, *, dry_run: bool = False) -> int:
    """执行一次分级保留清理并输出 JSON 汇总。"""
    from nom.bootstrap import create_platform

    platform = create_platform()
    data_dir = settings.platform.data_dir or platform.data_dir()
    clock = SystemClock()
    repository = SqliteRetentionRepository(settings.data.db_path, data_dir)

    queue: SqliteWriteQueue | None = None
    audit_service: AuditService | None = None
    if not dry_run:
        queue = SqliteWriteQueue(
            settings.data.db_path,
            max_size=settings.concurrency.write_queue_max,
            timeout_ms=settings.concurrency.write_queue_timeout_ms,
        )
        audit_repo = SqliteAuditRepository(settings.data.db_path, submit=queue.submit)
        audit_service = AuditService(writer=audit_repo, clock=clock)

    service = RetentionService(
        repository,
        settings.data.to_retention_policy(),
        clock=clock,
        audit=audit_service,
    )
    try:
        result = service.run(dry_run=dry_run, actor="cli", role="system")
    finally:
        if queue is not None:
            queue.close()

    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    _LOGGER.info(
        "保留清理完成：dry_run=%s removed=%d audit_written=%s",
        result.dry_run,
        result.removed_total,
        result.audit_written,
    )
    return 0
