"""单进程模式的本地写装配（保持既有行为不变）。

与 ``api_context``（多服务只读+转发）相对：本模块只在非 service 模式下使用，
创建进程内写队列、审计仓储与配置持久化回调。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.config_loader import resolve_default_config
from nom.adapters.config_override import write_settings_override
from nom.adapters.write_queue import SqliteWriteQueue
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.settings_service import SettingsService
from nom.ports.clock import Clock

__all__ = ["LocalWriteServices", "build_local_write_services", "settings_override_path"]


@dataclass(slots=True)
class LocalWriteServices:
    """单进程模式的审计与设置写入依赖。"""

    audit_service: AuditService
    audit_reader: SqliteAuditRepository
    settings_service: SettingsService
    audit_queue: SqliteWriteQueue


def settings_override_path(config_path: Path | None) -> Path:
    """返回设置页写入的 ``local.yaml`` 路径（与加载链同目录）。"""
    base = config_path or resolve_default_config()
    return base.parent / "local.yaml"


def build_local_write_services(
    settings: Settings,
    *,
    config_path: Path | None,
    clock: Clock,
) -> LocalWriteServices:
    """构造单进程本地写通道：全进程复用一个单写者队列（C-ARCH-19）。"""
    queue = SqliteWriteQueue(
        settings.data.db_path,
        max_size=settings.concurrency.write_queue_max,
        timeout_ms=settings.concurrency.write_queue_timeout_ms,
    )
    audit_repository = SqliteAuditRepository(settings.data.db_path, submit=queue.submit)
    return LocalWriteServices(
        audit_service=AuditService(writer=audit_repository, clock=clock),
        audit_reader=audit_repository,
        settings_service=SettingsService(
            settings,
            persist=lambda candidate: write_settings_override(
                settings_override_path(config_path), candidate
            ),
        ),
        audit_queue=queue,
    )
