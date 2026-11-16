"""进程间契约（D-03、ADR-0006 §2）。

跨进程边界禁止裸 dict：请求/响应一律 Pydantic 模型，带显式契约版本。
内部写接口只暴露白名单操作（最小权限），未知操作由 ``WriteOperation``
枚举直接拒绝。非审计写操作的载荷放在 ``payload_json``，由 ``nom-writer``
在边界用 ``nom.services.payloads`` 中的强类型模型重新校验。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from nom.api.schemas.health import HealthCheckItem, ServiceHealth

__all__ = [
    "INTERNAL_API_VERSION",
    "AuditRecordPayload",
    "HealthCheckItem",
    "ServiceHealth",
    "WriteAck",
    "WriteOperation",
    "WriteRequest",
]

INTERNAL_API_VERSION = "v1"


class WriteOperation(StrEnum):
    """内部写操作白名单（新增操作必须评审，不得由调用方任意指定）。"""

    AUDIT_APPEND = "audit.append"
    USER_CREATE = "user.create"
    USER_UPDATE_PASSWORD = "user.update_password"
    USER_UPDATE_ROLE = "user.update_role"
    USER_SET_DISABLED = "user.set_disabled"
    USER_SOFT_DELETE = "user.soft_delete"
    USER_BUMP_SESSION = "user.bump_session"
    USER_INCREMENT_FAILED = "user.increment_failed"
    USER_RESET_FAILED = "user.reset_failed"
    USER_SET_LOCKOUT = "user.set_lockout"
    WARNING_SAVE = "warning.save"
    SETTINGS_UPDATE = "settings.update"


class AuditRecordPayload(BaseModel):
    """审计记录载荷（不含口令、令牌、会话值）。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ts: str = Field(description="ISO 8601 UTC 时间戳")
    action: str = Field(description="审计动作枚举值")
    actor: str = Field(default="anonymous", max_length=128)
    role: str = Field(default="anonymous", max_length=64)
    target_type: str = Field(default="", max_length=128)
    target_id: str = Field(default="", max_length=256)
    result: str = Field(default="success", max_length=32)
    request_id: str = Field(default="", max_length=128)
    detail_json: str = Field(default="{}", description="预格式化 JSON 文本")


class WriteRequest(BaseModel):
    """内部写请求信封。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    api_version: Literal["v1"] = INTERNAL_API_VERSION
    operation: WriteOperation
    audit: AuditRecordPayload | None = None
    payload_json: str = Field(default="{}", description="非审计操作的强类型载荷（JSON 文本）")


class WriteAck(BaseModel):
    """内部写应答。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    api_version: Literal["v1"] = INTERNAL_API_VERSION
    operation: WriteOperation
    record_id: int = Field(ge=0, description="落库记录标识（审计为自增 id，其余为 0）")
    value: int | None = Field(default=None, description="写操作返回值（如失败次数、会话版本）")
