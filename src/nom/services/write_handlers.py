"""``nom-writer`` 内部写操作分发（D-03、ADR-0006 §3）。

- 唯一持有可写 SQLite 连接的进程；
- 每个操作在边界用强类型 Pydantic 载荷重新校验；
- 审计写经既有单写者队列；其余业务写在本进程内以互斥锁串行、短事务落库，
  避免多线程路由并发开写事务（D-03「禁止跨服务共享写事务」）。
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.auth_repository import AuthRepository
from nom.adapters.config_loader import resolve_default_config
from nom.adapters.config_override import write_settings_override
from nom.adapters.warning_sqlite import SqliteWarningRepository
from nom.application.config import (
    ExternalSourcesConfig,
    QualityGateConfig,
    RetentionConfig,
    Settings,
)
from nom.application.errors import AppError, ErrorCode
from nom.domain.warning import WarningRecord, WarningStatus
from nom.ports.clock import Clock
from nom.services.contracts import WriteAck, WriteOperation
from nom.services.payloads import (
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

__all__ = ["WriterDispatcher"]

_LOGGER = logging.getLogger("nom.services.write_handlers")


@dataclass(slots=True)
class WriterDispatcher:
    """把白名单操作分发到 writer 进程内的写仓储。"""

    db_path: Path
    audit_repository: SqliteAuditRepository
    settings: Settings
    clock: Clock
    config_path: Path | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _users: AuthRepository = field(init=False)
    _warnings: SqliteWarningRepository = field(init=False)

    def __post_init__(self) -> None:
        self._users = AuthRepository(self.db_path)
        self._warnings = SqliteWarningRepository(_db_path=self.db_path, _clock=self.clock)

    def dispatch(self, operation: WriteOperation, payload_json: str) -> WriteAck:
        """执行写操作并返回应答；未知操作/非法载荷返回 400。"""
        if operation is WriteOperation.AUDIT_APPEND:
            raise AppError(ErrorCode.BAD_REQUEST, "审计写必须携带 audit 载荷")
        handler = _HANDLERS.get(operation)
        if handler is None:  # pragma: no cover - 枚举已穷尽
            raise AppError(ErrorCode.BAD_REQUEST, f"不支持的写操作：{operation}")
        try:
            value = handler(self, payload_json)
        except AppError:
            raise
        except Exception as exc:  # noqa: BLE001 - 载荷/写失败统一转为 400/503
            _LOGGER.exception("内部写操作失败：%s", operation)
            raise AppError(ErrorCode.BAD_REQUEST, f"写操作失败：{operation}") from exc
        return WriteAck(operation=operation, record_id=0, value=value)

    # -- 各操作实现 ----------------------------------------------------
    def _user_create(self, payload_json: str) -> int | None:
        payload = _load(UserCreatePayload, payload_json)
        with self._lock:
            self._users.create_user(
                id=payload.id,
                username=payload.username,
                password_hash=payload.password_hash,
                salt=payload.salt,
                role=payload.role,
                is_first_login=payload.is_first_login,
                now=_parse_ts(payload.now),
                created_by=payload.created_by,
            )
        return None

    def _user_password(self, payload_json: str) -> int | None:
        payload = _load(UserPasswordPayload, payload_json)
        with self._lock:
            self._users.update_password(
                payload.user_id,
                payload.password_hash,
                payload.salt,
                is_first_login=payload.is_first_login,
                now=_parse_ts(payload.now),
            )
        return None

    def _user_role(self, payload_json: str) -> int | None:
        payload = _load(UserRolePayload, payload_json)
        with self._lock:
            self._users.update_role(payload.user_id, payload.role, _parse_ts(payload.now))
        return None

    def _user_disabled(self, payload_json: str) -> int | None:
        payload = _load(UserDisabledPayload, payload_json)
        with self._lock:
            self._users.set_disabled(payload.user_id, payload.disabled, _parse_ts(payload.now))
        return None

    def _user_delete(self, payload_json: str) -> int | None:
        payload = _load(UserSoftDeletePayload, payload_json)
        with self._lock:
            self._users.soft_delete(payload.user_id, _parse_ts(payload.now))
        return None

    def _user_bump(self, payload_json: str) -> int:
        payload = _load(UserBumpSessionPayload, payload_json)
        with self._lock:
            return self._users.bump_session_version(payload.user_id, _parse_ts(payload.now))

    def _user_increment(self, payload_json: str) -> int:
        payload = _load(UserTimePayload, payload_json)
        with self._lock:
            return self._users.increment_failed_attempts(payload.user_id, _parse_ts(payload.now))

    def _user_reset(self, payload_json: str) -> int | None:
        payload = _load(UserTimePayload, payload_json)
        with self._lock:
            self._users.reset_failed_attempts(payload.user_id, _parse_ts(payload.now))
        return None

    def _user_lockout(self, payload_json: str) -> int | None:
        payload = _load(UserLockoutPayload, payload_json)
        with self._lock:
            self._users.set_lockout(
                payload.user_id,
                _parse_ts(payload.locked_until),
                _parse_ts(payload.now),
            )
        return None

    def _warning_save(self, payload_json: str) -> int | None:
        payload = _load(WarningSavePayload, payload_json)
        with self._lock:
            self._warnings.save(_to_warning(payload))
        return None

    def _settings_update(self, payload_json: str) -> int | None:
        payload = _load(SettingsUpdatePayload, payload_json)
        candidate = _apply_settings(self.settings, payload)
        issues = candidate.validate()
        if issues:
            detail = "；".join(f"{item.field} {item.message}" for item in issues)
            raise AppError(ErrorCode.BAD_REQUEST, f"配置校验失败：{detail}")
        path = _override_path(self.config_path)
        with self._lock:
            write_settings_override(path, candidate)
        return None


_HANDLERS = {
    WriteOperation.USER_CREATE: WriterDispatcher._user_create,
    WriteOperation.USER_UPDATE_PASSWORD: WriterDispatcher._user_password,
    WriteOperation.USER_UPDATE_ROLE: WriterDispatcher._user_role,
    WriteOperation.USER_SET_DISABLED: WriterDispatcher._user_disabled,
    WriteOperation.USER_SOFT_DELETE: WriterDispatcher._user_delete,
    WriteOperation.USER_BUMP_SESSION: WriterDispatcher._user_bump,
    WriteOperation.USER_INCREMENT_FAILED: WriterDispatcher._user_increment,
    WriteOperation.USER_RESET_FAILED: WriterDispatcher._user_reset,
    WriteOperation.USER_SET_LOCKOUT: WriterDispatcher._user_lockout,
    WriteOperation.WARNING_SAVE: WriterDispatcher._warning_save,
    WriteOperation.SETTINGS_UPDATE: WriterDispatcher._settings_update,
}


def _load(model: type, payload_json: str) -> object:
    """按操作模型重新校验载荷；非法载荷转 400。"""
    try:
        return model.model_validate_json(payload_json)
    except Exception as exc:  # noqa: BLE001 - Pydantic 校验失败统一 400
        raise AppError(ErrorCode.BAD_REQUEST, "写载荷校验失败") from exc


def _parse_ts(value: str) -> datetime:
    """解析 ISO 8601 时间戳。"""
    return datetime.fromisoformat(value)


def _to_warning(payload: WarningSavePayload) -> WarningRecord:
    """载荷 → 领域记录。"""
    return WarningRecord(
        id=payload.id,
        equipment_id=payload.equipment_id,
        sensor_id=payload.sensor_id,
        type=payload.type,
        severity=payload.severity,
        message=payload.message,
        status=WarningStatus(payload.status),
        created_at=_parse_ts(payload.created_at) if payload.created_at else None,
        acknowledged_at=(_parse_ts(payload.acknowledged_at) if payload.acknowledged_at else None),
        acknowledged_by=payload.acknowledged_by,
        feedback=payload.feedback,
        feedback_at=_parse_ts(payload.feedback_at) if payload.feedback_at else None,
        feedback_by=payload.feedback_by,
    )


def _apply_settings(base: Settings, payload: SettingsUpdatePayload) -> Settings:
    """把设置补丁应用到 writer 本地基准配置（不改变敏感字段）。"""
    data = replace(
        base.data,
        retention_days=payload.retention_days,
        quality_gate=QualityGateConfig(
            range_check=payload.quality_gate.range_check,
            jump_rate_limit=payload.quality_gate.jump_rate_limit,
            flatline_points=payload.quality_gate.flatline_points,
        ),
        retention=RetentionConfig(
            time_series_days=payload.retention.time_series_days,
            structured_days=payload.retention.structured_days,
            unstructured_days=payload.retention.unstructured_days,
            audit_days=payload.retention.audit_days,
        ),
    )
    diagnosis = replace(
        base.diagnosis,
        confidence_high=payload.diagnosis.confidence_high,
        confidence_low=payload.diagnosis.confidence_low,
        min_valid_sensors=payload.diagnosis.min_valid_sensors,
        health_weights=payload.diagnosis.health_weights,
    )
    external = base.external_sources
    if payload.update_data_sources:
        patched = {item.name: item for item in payload.data_sources}
        unknown = sorted(set(patched) - {source.name for source in external.sources})
        if unknown:
            raise AppError(ErrorCode.BAD_REQUEST, f"未知数据源：{', '.join(unknown)}")
        external = ExternalSourcesConfig(
            enabled=external.enabled,
            sources=tuple(
                replace(
                    source,
                    poll_interval_ms=patched[source.name].poll_interval_ms,
                    timeout_seconds=patched[source.name].timeout_seconds,
                    quality_fallback=patched[source.name].quality_fallback,
                )
                if source.name in patched
                else source
                for source in external.sources
            ),
        )
    return replace(base, data=data, diagnosis=diagnosis, external_sources=external)


def _override_path(config_path: Path | None) -> Path:
    """返回设置页写入的 ``local.yaml`` 路径（与加载链同目录）。"""
    base = config_path or resolve_default_config()
    return base.parent / "local.yaml"
