"""用户生命周期应用服务（F-SYS-08、AC-SYS-06）。

职责：
- 用户创建、角色变更、禁用/启用、软删除、管理员重置口令；
- 口令强度与角色/用户名约束校验；
- 最后一名管理员与自我锁定保护；
- 所有管理动作写审计（不含口令明文）。

本模块不依赖 Web 框架；身份（actor）由路由层从已认证会话传入。
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from nom.application.audit_service import AuditService
from nom.application.errors import AppError, ErrorCode
from nom.domain.audit import AuditAction, AuditResult
from nom.domain.auth import (
    PasswordPolicyError,
    hash_password,
    validate_password_strength,
)
from nom.ports.auth_repository import UserAlreadyExistsError, UserRepository, UserRow
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen
from nom.ports.rng import Rng

__all__ = ["UserService", "UserView"]

_LOGGER = logging.getLogger("nom.application.users")

_ALLOWED_ROLES = frozenset({"admin", "operator", "viewer"})
_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


@dataclass(frozen=True, slots=True)
class UserView:
    """用户对外视图（不含凭证字段）。"""

    id: str
    username: str
    role: str
    disabled: bool
    must_change_password: bool
    created_by: str = ""


def _view(row: UserRow) -> UserView:
    """把持久化行转换为脱敏视图。"""
    return UserView(
        id=row.id,
        username=row.username,
        role=row.role,
        disabled=row.disabled or row.deleted_at is not None,
        must_change_password=row.is_first_login,
        created_by=row.created_by,
    )


class UserService:
    """用户管理用例服务。"""

    __slots__ = ("_repository", "_rng", "_clock", "_idgen", "_audit")

    def __init__(
        self,
        *,
        repository: UserRepository,
        rng: Rng,
        clock: Clock,
        idgen: IdGen,
        audit: AuditService | None = None,
    ) -> None:
        self._repository = repository
        self._rng = rng
        self._clock = clock
        self._idgen = idgen
        self._audit = audit

    # -- 查询 ----------------------------------------------------------
    def list_users(self, *, include_deleted: bool = False) -> tuple[UserView, ...]:
        """返回用户列表（默认不含软删用户）。"""
        return tuple(
            _view(row) for row in self._repository.list_users(include_deleted=include_deleted)
        )

    # -- 命令 ----------------------------------------------------------
    def create_user(
        self,
        *,
        username: str,
        role: str,
        password: str | None,
        actor: str,
        actor_role: str,
        actor_id: str,
    ) -> tuple[UserView, str | None]:
        """创建用户；未提供口令时生成一次性临时口令并返回明文。"""
        name = username.strip()
        self._validate_username(name)
        self._validate_role(role)
        temporary = password is None
        plain = password or self._generate_password()
        try:
            validate_password_strength(plain)
        except PasswordPolicyError as exc:
            self._record(
                AuditAction.USER_CREATE,
                actor=actor,
                role=actor_role,
                target_id=name,
                result=AuditResult.FAILURE,
                detail={"reason": "weak_password"},
            )
            raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc

        salt = self._rng.token_bytes(32)
        now = self._clock.now_utc()
        user_id = self._idgen.new_id()
        try:
            self._repository.create_user(
                id=user_id,
                username=name,
                password_hash=hash_password(plain, salt),
                salt=salt.hex(),
                role=role,
                is_first_login=True,
                now=now,
                created_by=actor,
            )
        except UserAlreadyExistsError as exc:
            self._record(
                AuditAction.USER_CREATE,
                actor=actor,
                role=actor_role,
                target_id=name,
                result=AuditResult.FAILURE,
                detail={"reason": "duplicate_username"},
            )
            raise AppError(ErrorCode.CONFLICT, "用户名已存在") from exc

        self._record(
            AuditAction.USER_CREATE,
            actor=actor,
            role=actor_role,
            target_id=user_id,
            detail={"username": name, "role": role},
        )
        row = self._repository.get_user_by_id(user_id)
        if row is None:  # pragma: no cover - 刚写入必然存在
            raise AppError(ErrorCode.INTERNAL, "用户创建后读取失败")
        return _view(row), (plain if temporary else None)

    def update_user(
        self,
        *,
        user_id: str,
        role: str | None,
        disabled: bool | None,
        actor: str,
        actor_role: str,
        actor_id: str,
    ) -> UserView:
        """更新角色和/或禁用状态。"""
        if role is not None:
            self._validate_role(role)
        target = self._require_user(user_id)
        if target.deleted_at is not None:
            raise AppError(ErrorCode.NOT_FOUND, "用户不存在")

        if role is not None and role != target.role:
            if target.id == actor_id:
                raise AppError(ErrorCode.BAD_REQUEST, "不能修改自己的角色")
            self._ensure_not_last_admin(target, action="降级")
            now = self._clock.now_utc()
            self._repository.update_role(target.id, role, now)
            self._record(
                AuditAction.USER_UPDATE,
                actor=actor,
                role=actor_role,
                target_id=target.id,
                detail={"field": "role", "from": target.role, "to": role},
            )

        if disabled is not None and disabled != target.disabled:
            if disabled and target.id == actor_id:
                raise AppError(ErrorCode.BAD_REQUEST, "不能禁用当前登录账号")
            if disabled:
                self._ensure_not_last_admin(target, action="禁用")
            now = self._clock.now_utc()
            self._repository.set_disabled(target.id, disabled, now)
            self._record(
                AuditAction.USER_DISABLE if disabled else AuditAction.USER_ENABLE,
                actor=actor,
                role=actor_role,
                target_id=target.id,
                detail={"username": target.username},
            )

        refreshed = self._repository.get_user_by_id(target.id)
        if refreshed is None:  # pragma: no cover - 软删与并发删除窗口
            raise AppError(ErrorCode.NOT_FOUND, "用户不存在")
        return _view(refreshed)

    def reset_password(
        self,
        *,
        user_id: str,
        actor: str,
        actor_role: str,
        actor_id: str,
    ) -> str:
        """管理员重置口令，返回一次性临时口令（不写审计明文）。"""
        if user_id == actor_id:
            raise AppError(ErrorCode.BAD_REQUEST, "请使用“修改密码”重置自己的口令")
        target = self._require_user(user_id)
        if target.deleted_at is not None:
            raise AppError(ErrorCode.NOT_FOUND, "用户不存在")

        plain = self._generate_password()
        validate_password_strength(plain)
        salt = self._rng.token_bytes(32)
        now = self._clock.now_utc()
        self._repository.update_password(
            target.id,
            hash_password(plain, salt),
            salt.hex(),
            is_first_login=True,
            now=now,
        )
        self._record(
            AuditAction.USER_PASSWORD_RESET,
            actor=actor,
            role=actor_role,
            target_id=target.id,
            detail={"username": target.username},
        )
        return plain

    def delete_user(
        self,
        *,
        user_id: str,
        actor: str,
        actor_role: str,
        actor_id: str,
    ) -> None:
        """软删除用户（保留历史与审计追溯）。"""
        if user_id == actor_id:
            raise AppError(ErrorCode.BAD_REQUEST, "不能删除当前登录账号")
        target = self._require_user(user_id)
        if target.deleted_at is not None:
            raise AppError(ErrorCode.NOT_FOUND, "用户不存在")
        self._ensure_not_last_admin(target, action="删除")
        self._repository.soft_delete(target.id, self._clock.now_utc())
        self._record(
            AuditAction.USER_DELETE,
            actor=actor,
            role=actor_role,
            target_id=target.id,
            detail={"username": target.username},
        )

    # -- 内部 ----------------------------------------------------------
    def _require_user(self, user_id: str) -> UserRow:
        row = self._repository.get_user_by_id(user_id)
        if row is None:
            raise AppError(ErrorCode.NOT_FOUND, "用户不存在")
        return row

    def _ensure_not_last_admin(self, target: UserRow, *, action: str) -> None:
        """禁止把最后一名启用管理员禁用/降级/删除。"""
        if target.role != "admin" or target.disabled:
            return
        if self._repository.count_active_admins(exclude_id=target.id) == 0:
            raise AppError(ErrorCode.BAD_REQUEST, f"不能{action}最后一名管理员")

    def _validate_username(self, username: str) -> None:
        if not _USERNAME_PATTERN.match(username):
            raise AppError(
                ErrorCode.BAD_REQUEST,
                "用户名只能包含字母、数字、下划线、点或连字符，且以字母或数字开头",
            )

    def _validate_role(self, role: str) -> None:
        if role not in _ALLOWED_ROLES:
            raise AppError(ErrorCode.BAD_REQUEST, "角色只能是 admin/operator/viewer")

    def _generate_password(self) -> str:
        """生成满足强度要求的一次性口令（字母大小写 + 数字）。"""
        for _ in range(10):
            candidate = f"Nom{self._rng.token_urlsafe(9)}9"
            try:
                validate_password_strength(candidate)
            except PasswordPolicyError:
                continue
            return candidate
        raise AppError(ErrorCode.INTERNAL, "临时口令生成失败")

    def _record(
        self,
        action: AuditAction,
        *,
        actor: str,
        role: str,
        target_id: str,
        result: AuditResult = AuditResult.SUCCESS,
        detail: dict[str, object] | None = None,
    ) -> None:
        """写审计；审计不可用时不阻断用户管理（启动期最小应用）。"""
        if self._audit is None:
            return
        try:
            self._audit.record(
                action=action,
                actor=actor,
                role=role,
                target_type="user",
                target_id=target_id,
                result=result,
                detail_json=json.dumps(detail or {}, ensure_ascii=False),
            )
        except AppError:
            raise
        except Exception:  # noqa: BLE001 - 审计故障不得把成功操作变成 500
            _LOGGER.exception("用户管理审计写入失败：action=%s target=%s", action, target_id)
