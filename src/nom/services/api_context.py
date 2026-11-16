"""``nom-api`` 多服务模式装配（D-03、ADR-0006 §2/§3）。

把只读仓储、回环写客户端与转发代理集中到一处，避免 ``bootstrap.serve``
继续膨胀（单文件 ≤400 行）。本模块不启动服务器，只构造依赖。
"""

from __future__ import annotations

from dataclasses import dataclass

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.auth_repository import AuthRepository
from nom.adapters.warning_readonly import ReadonlyWarningRepository
from nom.adapters.warning_repository_ext import WarningRepositoryExt
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.operations_service import OperationsService
from nom.application.settings_service import SettingsService
from nom.application.warning_service import WarningService
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen
from nom.services.forwarding import (
    ForwardingUserRepository,
    ForwardingWarningRepository,
    LoopbackSettingsPersist,
    make_readonly_audit_repository,
)
from nom.services.loopback import LoopbackWriteClient
from nom.services.readonly_operations import ReadonlyOperationsRepository
from nom.services.registry import internal_base_url

__all__ = ["ApiServiceContext", "build_api_service_context"]


@dataclass(slots=True)
class ApiServiceContext:
    """api 进程所需的只读/转发依赖集合。"""

    auth_repository: ForwardingUserRepository
    audit_service: AuditService
    audit_reader: SqliteAuditRepository
    settings_service: SettingsService
    warning_service: WarningService
    warning_repo_ext: WarningRepositoryExt
    ops_service: OperationsService


def build_api_service_context(
    settings: Settings, *, clock: Clock, idgen: IdGen
) -> ApiServiceContext:
    """构造 api 多服务模式依赖：无写队列、无可写 SQLite 连接。"""
    db_path = settings.data.db_path
    write_client = LoopbackWriteClient(internal_base_url("writer"))
    return ApiServiceContext(
        auth_repository=ForwardingUserRepository(
            readonly=AuthRepository(db_path, readonly=True),
            client=write_client,
        ),
        audit_service=AuditService(writer=write_client, clock=clock),
        audit_reader=make_readonly_audit_repository(db_path),
        settings_service=SettingsService(
            settings,
            persist=LoopbackSettingsPersist(write_client),
        ),
        warning_service=WarningService(
            _repo=ForwardingWarningRepository(
                readonly=ReadonlyWarningRepository(db_path),
                client=write_client,
                clock=clock,
            ),
            _clock=clock,
        ),
        warning_repo_ext=WarningRepositoryExt(db_path, clock),
        ops_service=OperationsService(
            ReadonlyOperationsRepository(db_path),
            idgen=idgen,
            clock=clock,
        ),
    )
