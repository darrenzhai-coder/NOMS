"""组件测试装配辅助（非 fixture，供 conftest 与测试复用）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.auth_repository import AuthRepository
from nom.adapters.clock_system import SystemClock
from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.adapters.rng_system import SystemRng
from nom.adapters.write_queue import SqliteWriteQueue
from nom.api.app import create_app
from nom.application.audit_service import AuditService
from nom.application.config import AppConfig, AuthConfig, DataConfig, PlatformConfig, Settings
from nom.application.self_check import CheckItem, summarize
from nom.db.schema import upgrade_to_head
from nom.domain.auth import hash_password
from nom.ports.audit import AuditWriter

__all__ = ["AppEnv", "PASSWORD", "build_env"]

PASSWORD = "Nom@2026test"
_SALT = b"\x5a" * 32
_DIGEST = hash_password(PASSWORD, _SALT)
_ROLES = (
    ("u-admin", "admin", "admin"),
    ("u-operator", "operator", "operator"),
    ("u-viewer", "viewer", "viewer"),
    ("u-auditor", "auditor", "auditor"),
)


@dataclass
class AppEnv:
    """测试应用及可访问的仓储。"""

    app: FastAPI
    repository: AuthRepository
    audit_repository: SqliteAuditRepository | None = None
    queue: SqliteWriteQueue | None = None


def _seed(repository: AuthRepository, now: datetime) -> None:
    """写入固定角色的测试用户（密码统一为 ``PASSWORD``）。"""
    for user_id, username, role in _ROLES:
        repository.create_user(
            id=user_id,
            username=username,
            password_hash=_DIGEST,
            salt=_SALT.hex(),
            role=role,
            is_first_login=False,
            now=now,
        )


def build_env(
    tmp_path: Path,
    *,
    with_audit: bool = False,
    audit_writer: AuditWriter | None = None,
    max_queue_size: int = 64,
) -> AppEnv:
    """构造已迁移、已播种、启用 RBAC 的应用。"""
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    repository = AuthRepository(db_path)
    _seed(repository, datetime(2026, 1, 1, tzinfo=UTC))

    settings = Settings(
        app=AppConfig(),
        data=DataConfig(db_path=db_path),
        platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False),
        auth=AuthConfig(csrf_enabled=False, bootstrap_admin="disabled"),
    )

    queue: SqliteWriteQueue | None = None
    audit_repository: SqliteAuditRepository | None = None
    audit_service: AuditService | None = None
    if audit_writer is not None:
        audit_service = AuditService(writer=audit_writer, clock=SystemClock())
    elif with_audit:
        queue = SqliteWriteQueue(db_path, max_size=max_queue_size, timeout_ms=1000)
        audit_repository = SqliteAuditRepository(db_path, submit=queue.submit)
        audit_service = AuditService(writer=audit_repository, clock=SystemClock())

    app = create_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        clock=SystemClock(),
        rng=SystemRng(),
        auth_repository=repository,
        audit=audit_service,
        audit_reader=audit_repository,
        collect=lambda: summarize((CheckItem("config", True, "ok"),)),
    )
    return AppEnv(
        app=app,
        repository=repository,
        audit_repository=audit_repository,
        queue=queue,
    )
