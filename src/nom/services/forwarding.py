"""只读服务的写转发适配器（D-03、ADR-0006 §2/§3）。

``nom-api`` 等只读服务通过本模块把业务写统一提交到 ``nom-writer``：

- 读路径：只读仓储（``mode=ro``），不持有可能写入的连接；
- 写路径：``LoopbackWriteClient`` → ``POST /internal/v1/writes``；
- writer 不可达时由客户端抛 ``AppError(UNAVAILABLE)``（映射 503），
  绝不回退到本地写。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.warning_readonly import ReadonlyWarningRepository
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.domain.warning import WarningRecord, WarningStatus
from nom.ports.auth_repository import UserRepository, UserRow
from nom.services.contracts import WriteOperation
from nom.services.loopback import LoopbackWriteClient
from nom.services.payloads import (
    DataSourcePatchPayload,
    DiagnosisPayload,
    QualityGatePayload,
    RetentionPayload,
    SettingsUpdatePayload,
    UserBumpSessionPayload,
    UserCreatePayload,
    UserDisabledPayload,
    UserLockoutPayload,
    UserPasswordPayload,
    UserRolePayload,
    UserSoftDeletePayload,
    UserTimePayload,
    WarningSavePayload,
)

__all__ = [
    "ForwardingUserRepository",
    "ForwardingWarningRepository",
    "LoopbackSettingsPersist",
    "make_readonly_audit_repository",
]


def _iso(value: datetime) -> str:
    return value.isoformat()


def make_readonly_audit_repository(db_path: Path) -> SqliteAuditRepository:
    """构造只读审计仓储（读方法可用，``append`` 被明确拒绝）。"""

    def _reject(_op: object) -> int:
        raise AppError(ErrorCode.UNAVAILABLE, "只读服务不得本地写审计")

    return SqliteAuditRepository(db_path, submit=_reject)


@dataclass(frozen=True, slots=True)
class ForwardingUserRepository:
    """用户仓储代理：读走只读库，写转发到 writer。"""

    readonly: UserRepository
    client: LoopbackWriteClient

    # -- 查询 ----------------------------------------------------------
    def count_users(self) -> int:
        return self.readonly.count_users()

    def get_user_by_username(self, username: str) -> UserRow | None:
        return self.readonly.get_user_by_username(username)

    def get_user_by_id(self, user_id: str) -> UserRow | None:
        return self.readonly.get_user_by_id(user_id)

    def list_users(self, *, include_deleted: bool = False):
        return self.readonly.list_users(include_deleted=include_deleted)

    def count_active_admins(self, *, exclude_id: str | None = None) -> int:
        return self.readonly.count_active_admins(exclude_id=exclude_id)

    # -- 写入（转发） --------------------------------------------------
    def create_user(
        self,
        *,
        id: str,
        username: str,
        password_hash: str,
        salt: str,
        role: str,
        is_first_login: bool,
        now: datetime,
        created_by: str = "",
    ) -> None:
        self.client.call(
            WriteOperation.USER_CREATE,
            UserCreatePayload(
                id=id,
                username=username,
                password_hash=password_hash,
                salt=salt,
                role=role,
                is_first_login=is_first_login,
                now=_iso(now),
                created_by=created_by,
            ),
        )

    def update_password(
        self,
        user_id: str,
        password_hash: str,
        salt: str,
        *,
        is_first_login: bool = False,
        now: datetime,
    ) -> None:
        self.client.call(
            WriteOperation.USER_UPDATE_PASSWORD,
            UserPasswordPayload(
                user_id=user_id,
                password_hash=password_hash,
                salt=salt,
                is_first_login=is_first_login,
                now=_iso(now),
            ),
        )

    def increment_failed_attempts(self, user_id: str, now: datetime) -> int:
        ack = self.client.call(
            WriteOperation.USER_INCREMENT_FAILED,
            UserTimePayload(user_id=user_id, now=_iso(now)),
        )
        return ack.value or 0

    def reset_failed_attempts(self, user_id: str, now: datetime) -> None:
        self.client.call(
            WriteOperation.USER_RESET_FAILED,
            UserTimePayload(user_id=user_id, now=_iso(now)),
        )

    def set_lockout(self, user_id: str, locked_until: datetime, now: datetime) -> None:
        self.client.call(
            WriteOperation.USER_SET_LOCKOUT,
            UserLockoutPayload(
                user_id=user_id,
                locked_until=_iso(locked_until),
                now=_iso(now),
            ),
        )

    def update_role(self, user_id: str, role: str, now: datetime) -> None:
        self.client.call(
            WriteOperation.USER_UPDATE_ROLE,
            UserRolePayload(user_id=user_id, role=role, now=_iso(now)),
        )

    def set_disabled(self, user_id: str, disabled: bool, now: datetime) -> None:
        self.client.call(
            WriteOperation.USER_SET_DISABLED,
            UserDisabledPayload(user_id=user_id, disabled=disabled, now=_iso(now)),
        )

    def soft_delete(self, user_id: str, now: datetime) -> None:
        self.client.call(
            WriteOperation.USER_SOFT_DELETE,
            UserSoftDeletePayload(user_id=user_id, now=_iso(now)),
        )

    def bump_session_version(self, user_id: str, now: datetime) -> int:
        ack = self.client.call(
            WriteOperation.USER_BUMP_SESSION,
            UserBumpSessionPayload(user_id=user_id, now=_iso(now)),
        )
        return ack.value or 0


@dataclass(frozen=True, slots=True)
class ForwardingWarningRepository:
    """预警仓储代理：查询只读，写转发到 writer。"""

    readonly: ReadonlyWarningRepository
    client: LoopbackWriteClient
    clock: object

    def save(self, warning: WarningRecord) -> None:
        self.client.call(WriteOperation.WARNING_SAVE, _warning_payload(warning))

    def get(self, warning_id: str) -> WarningRecord | None:
        return self.readonly.get(warning_id)

    def get_all(self) -> list[WarningRecord]:
        return self.readonly.get_all()

    def get_active(self) -> list[WarningRecord]:
        return self.readonly.get_active()

    def get_by_equipment(self, equipment_id: str) -> list[WarningRecord]:
        return self.readonly.get_by_equipment(equipment_id)

    def get_by_sensor(self, sensor_id: str) -> list[WarningRecord]:
        return self.readonly.get_by_sensor(sensor_id)

    def get_by_status(self, status: WarningStatus) -> list[WarningRecord]:
        return self.readonly.get_by_status(status)

    def get_by_severity(self, severity: str) -> list[WarningRecord]:
        return self.readonly.get_by_severity(severity)

    def get_by_time_range(self, from_time=None, to_time=None) -> list[WarningRecord]:
        return self.readonly.get_by_time_range(from_time, to_time)

    def count_by_status(self) -> dict[str, int]:
        return self.readonly.count_by_status()

    def count_by_severity(self) -> dict[str, int]:
        return self.readonly.count_by_severity()

    def count_by_type(self) -> dict[str, int]:
        return self.readonly.count_by_type()

    def acknowledge(self, warning_id: str, by: str) -> WarningRecord | None:
        return self._transition(warning_id, lambda item: item.acknowledge(by, self.clock))

    def silence(self, warning_id: str) -> WarningRecord | None:
        return self._transition(warning_id, lambda item: item.silence(self.clock))

    def resolve(self, warning_id: str) -> WarningRecord | None:
        return self._transition(warning_id, lambda item: item.resolve(self.clock))

    def reactivate(self, warning_id: str) -> WarningRecord | None:
        return self._transition(warning_id, lambda item: item.reactivate(self.clock))

    def add_feedback(self, warning_id: str, content: str, by: str) -> WarningRecord | None:
        return self._transition(warning_id, lambda item: item.add_feedback(content, by, self.clock))

    def _transition(self, warning_id: str, mutate) -> WarningRecord | None:
        current = self.readonly.get(warning_id)
        if current is None:
            return None
        updated = mutate(current)
        self.save(updated)
        return updated


def _warning_payload(warning: WarningRecord) -> WarningSavePayload:
    """领域记录 → 内部写载荷。"""
    return WarningSavePayload(
        id=warning.id,
        equipment_id=warning.equipment_id,
        sensor_id=warning.sensor_id,
        type=warning.type,
        severity=warning.severity,
        message=warning.message,
        status=warning.status.value,
        created_at=_iso(warning.created_at) if warning.created_at else None,
        acknowledged_at=_iso(warning.acknowledged_at) if warning.acknowledged_at else None,
        acknowledged_by=warning.acknowledged_by or "",
        feedback=warning.feedback,
        feedback_at=_iso(warning.feedback_at) if warning.feedback_at else None,
        feedback_by=warning.feedback_by or "",
    )


@dataclass(frozen=True, slots=True)
class LoopbackSettingsPersist:
    """设置持久化代理：把可编辑非敏感字段转发到 writer 落盘。"""

    client: LoopbackWriteClient

    def __call__(self, settings: Settings) -> None:
        self.client.call(
            WriteOperation.SETTINGS_UPDATE,
            SettingsUpdatePayload(
                retention_days=settings.data.retention_days,
                quality_gate=QualityGatePayload(
                    range_check=settings.data.quality_gate.range_check,
                    jump_rate_limit=settings.data.quality_gate.jump_rate_limit,
                    flatline_points=settings.data.quality_gate.flatline_points,
                ),
                retention=RetentionPayload(
                    time_series_days=settings.data.retention.time_series_days,
                    structured_days=settings.data.retention.structured_days,
                    unstructured_days=settings.data.retention.unstructured_days,
                    audit_days=settings.data.retention.audit_days,
                ),
                diagnosis=DiagnosisPayload(
                    confidence_high=settings.diagnosis.confidence_high,
                    confidence_low=settings.diagnosis.confidence_low,
                    min_valid_sensors=settings.diagnosis.min_valid_sensors,
                    health_weights=settings.diagnosis.health_weights,
                ),
                data_sources=tuple(
                    DataSourcePatchPayload(
                        name=source.name,
                        poll_interval_ms=source.poll_interval_ms,
                        timeout_seconds=source.timeout_seconds,
                        quality_fallback=source.quality_fallback,
                    )
                    for source in settings.external_sources.sources
                ),
                update_data_sources=bool(settings.external_sources.sources),
            ),
        )
