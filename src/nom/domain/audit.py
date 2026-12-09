"""审计日志领域模型与哈希链（F-SYS-09、ADR-0015）。

纯函数：哈希计算与链校验不访问数据库、不依赖框架。
``AuditEntry`` 是完整记录（含链字段）；``AuditRecord`` 是写入 DTO
（链字段由适配器在单写者事务内补齐）。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

__all__ = [
    "AuditAction",
    "AuditEntry",
    "AuditRecord",
    "AuditResult",
    "GENESIS_HASH",
    "canonical_fields",
    "compute_chain_hash",
    "verify_chain",
]

#: 首条记录的 ``prev_hash``（64 个 0）。
GENESIS_HASH = "0" * 64

_CHAIN_FIELDS = (
    "ts",
    "actor",
    "role",
    "action",
    "target_type",
    "target_id",
    "result",
    "request_id",
    "detail_json",
)


class AuditAction(StrEnum):
    """受控审计动作。新增动作需同步 ADR-0015。"""

    AUTH_LOGIN_SUCCESS = "auth_login_success"
    AUTH_LOGIN_FAILURE = "auth_login_failure"
    AUTH_LOGOUT = "auth_logout"
    AUTH_PASSWORD_CHANGE = "auth_password_change"
    ACCESS_DENIED = "access_denied"
    WARNING_ACK = "warning_ack"
    WARNING_SILENCE = "warning_silence"
    WARNING_RESOLVE = "warning_resolve"
    WARNING_REACTIVATE = "warning_reactivate"
    WARNING_FEEDBACK = "warning_feedback"
    CONFIG_CHANGE = "config_change"
    USER_MANAGE = "user_manage"
    USER_CREATE = "user_create"
    USER_UPDATE = "user_update"
    USER_DISABLE = "user_disable"
    USER_ENABLE = "user_enable"
    USER_DELETE = "user_delete"
    USER_PASSWORD_RESET = "user_password_reset"
    AUDIT_EXPORT = "audit_export"
    EXPORT = "export"
    BACKUP_CREATE = "backup_create"
    RESTORE_EXECUTE = "restore_execute"
    RETENTION_CLEANUP = "retention_cleanup"
    LLM_QUERY = "llm_query"
    LLM_FALLBACK = "llm_fallback"


class AuditResult(StrEnum):
    """审计结果。"""

    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """待写入的审计记录（不含链字段）。"""

    ts: str
    actor: str
    role: str
    action: str
    target_type: str
    target_id: str
    result: str
    request_id: str
    detail_json: str


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """完整审计记录（含链字段）。"""

    id: int
    ts: str
    actor: str
    role: str
    action: str
    target_type: str
    target_id: str
    result: str
    request_id: str
    detail_json: str
    prev_hash: str
    hash: str

    def chain_fields(self) -> dict[str, str]:
        """返回参与哈希计算的字段（不含 id/prev_hash/hash）。"""
        return {name: str(getattr(self, name)) for name in _CHAIN_FIELDS}


def canonical_fields(fields: dict[str, str]) -> str:
    """把参与哈希的字段序列化为规范化 JSON（键排序、无多余空白）。"""
    ordered = {name: str(fields.get(name, "")) for name in _CHAIN_FIELDS}
    return json.dumps(ordered, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def compute_chain_hash(prev_hash: str, fields: dict[str, str]) -> str:
    """计算 ``sha256(prev_hash + canonical(fields))`` 的十六进制摘要。"""
    payload = prev_hash + canonical_fields(fields)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_chain(entries: Sequence[AuditEntry]) -> bool:
    """逐条校验哈希链；任一 ``prev_hash`` 或 ``hash`` 不匹配返回 ``False``。"""
    previous = GENESIS_HASH
    for entry in entries:
        if entry.prev_hash != previous:
            return False
        expected = compute_chain_hash(previous, entry.chain_fields())
        if expected != entry.hash:
            return False
        previous = entry.hash
    return True
