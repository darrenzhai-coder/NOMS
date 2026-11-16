"""用户仓储端口（C-ARCH-02：api 经端口访问持久化，不直接依赖适配器）。

``UserRow`` 是伴随该协议的持久化 DTO，含凭证字段，仅在 ports/adapters/api
之间流转；领域层使用不含凭证的 ``User``（见 ``nom.domain.auth``）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

__all__ = ["UserAlreadyExistsError", "UserRow", "UserRepository"]


class UserAlreadyExistsError(ValueError):
    """用户名唯一约束冲突（由适配器转换，避免上层依赖具体数据库异常）。"""


@dataclass(frozen=True, slots=True)
class UserRow:
    """用户持久化行（含凭证哈希与盐值）。"""

    id: str
    username: str
    password_hash: str
    password_salt: str
    role: str
    is_first_login: bool
    failed_attempts: int
    locked_until: datetime | None
    # 生命周期字段（F-SYS-08、迁移 0010）；旧库升级后由默认值补齐。
    disabled: bool = False
    session_version: int = 0
    deleted_at: datetime | None = None
    created_by: str = ""

    @property
    def salt_bytes(self) -> bytes:
        """盐值十六进制文本解码为字节。"""
        return bytes.fromhex(self.password_salt)

    @property
    def is_active(self) -> bool:
        """账号可登录（未禁用且未软删除）。"""
        return not self.disabled and self.deleted_at is None


@runtime_checkable
class UserRepository(Protocol):
    """用户仓储协议（实现见 ``nom.adapters.auth_repository``）。"""

    def count_users(self) -> int:
        """返回用户总数（首启判断用）。"""
        ...

    def get_user_by_username(self, username: str) -> UserRow | None: ...

    def get_user_by_id(self, user_id: str) -> UserRow | None: ...

    def list_users(self, *, include_deleted: bool = False) -> Sequence[UserRow]: ...

    def count_active_admins(self, *, exclude_id: str | None = None) -> int: ...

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
    ) -> None: ...

    def update_password(
        self,
        user_id: str,
        password_hash: str,
        salt: str,
        *,
        is_first_login: bool = False,
        now: datetime,
    ) -> None: ...

    def increment_failed_attempts(self, user_id: str, now: datetime) -> int: ...

    def reset_failed_attempts(self, user_id: str, now: datetime) -> None: ...

    def set_lockout(self, user_id: str, locked_until: datetime, now: datetime) -> None: ...

    def update_role(self, user_id: str, role: str, now: datetime) -> None: ...

    def set_disabled(self, user_id: str, disabled: bool, now: datetime) -> None: ...

    def soft_delete(self, user_id: str, now: datetime) -> None: ...

    def bump_session_version(self, user_id: str, now: datetime) -> int: ...
