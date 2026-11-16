"""CLI 一次性动作的审计写入（--backup / --restore，ADR-0015）。

独立短生命周期写队列；审计失败不改变动作退出码，但记录错误日志。
"""

from __future__ import annotations

import logging

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.clock_system import SystemClock
from nom.adapters.write_queue import SqliteWriteQueue
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.domain.audit import AuditAction, AuditResult

__all__ = ["record_cli_audit"]

_LOGGER = logging.getLogger("nom.adapters.audit_cli")


def record_cli_audit(
    settings: Settings,
    action: AuditAction,
    result: AuditResult,
    detail_json: str = "{}",
) -> None:
    """写入 CLI 审计；任何异常只记录日志，不向上传播。"""
    queue: SqliteWriteQueue | None = None
    db_path = settings.data.db_path
    if not db_path.is_file():
        # 不得为写审计而创建空库：--backup 在库缺失时必须保持失败语义。
        _LOGGER.warning("数据库不存在，跳过 CLI 审计：%s", db_path.name)
        return
    try:
        queue = SqliteWriteQueue(db_path, max_size=16, timeout_ms=1500)
        repository = SqliteAuditRepository(db_path, submit=queue.submit)
        AuditService(writer=repository, clock=SystemClock()).record(
            action=action,
            actor="cli",
            role="system",
            target_type="database",
            target_id=db_path.name,
            result=result,
            detail_json=detail_json,
        )
    except Exception:  # noqa: BLE001 - 审计不可用不得阻断备份/恢复
        _LOGGER.exception("CLI 审计写入失败：action=%s", action.value)
    finally:
        if queue is not None:
            queue.close()
