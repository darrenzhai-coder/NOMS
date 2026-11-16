"""用户管理路由（G04、F-SYS-08、GB/T 46129 7.1.3/7.5.8）。

所有端点仅管理员可访问（``domain.authz`` 映射为 ``USER_MANAGE``）；
写操作校验 double-submit CSRF；停用/改密会递增会话版本，使旧会话立即失效。
"""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Query, Request

from nom.api.csrf import CSRF_COOKIE, verify_csrf
from nom.api.schemas.envelope import Envelope
from nom.api.schemas.users import (
    CreatedUserData,
    CreateUserRequest,
    ResetPasswordData,
    UpdateUserRequest,
    UserAdminPayload,
    UserListData,
)
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.application.user_service import UserService, UserView

__all__ = ["create_users_router"]


def _payload(view: UserView) -> UserAdminPayload:
    """把应用层视图转换为前端契约模型。"""
    return UserAdminPayload(
        id=view.id,
        username=view.username,
        role=view.role,
        disabled=view.disabled,
        mustChangePassword=view.must_change_password,
        createdBy=view.created_by,
    )


def _actor(request: Request) -> tuple[str, str, str]:
    """从已认证请求中读取操作人身份。"""
    actor_id = str(getattr(request.state, "user_id", "") or "")
    actor = str(getattr(request.state, "username", "") or "")
    role = str(getattr(request.state, "role", "") or "")
    if not actor_id or not actor:
        raise AppError(ErrorCode.UNAUTHORIZED, "未认证")
    return actor_id, actor, role


def create_users_router(
    *,
    settings: Settings,
    service: UserService,
) -> APIRouter:
    """创建用户管理路由（挂载时由 ``app.include_router(prefix="/api")`` 加前缀）。"""
    router = APIRouter(tags=["用户管理"])

    @router.get("/users", response_model=Envelope, summary="用户列表")
    async def list_users(
        request: Request,
        include_deleted: bool = Query(default=False),
    ) -> Envelope:
        """返回用户列表；默认不含软删用户。"""
        _actor(request)
        views = service.list_users(include_deleted=include_deleted)
        data = UserListData(items=[_payload(view) for view in views], total=len(views))
        return Envelope.success(data=data)

    @router.post("/users", response_model=Envelope, summary="创建用户")
    async def create_user(
        request: Request,
        body: CreateUserRequest,
        csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    ) -> Envelope:
        """创建用户；未提供口令时返回一次性临时口令。"""
        verify_csrf(request, settings, csrf_cookie)
        actor_id, actor, role = _actor(request)
        view, temporary = service.create_user(
            username=body.username,
            role=body.role,
            password=body.password,
            actor=actor,
            actor_role=role,
            actor_id=actor_id,
        )
        return Envelope.success(
            data=CreatedUserData(user=_payload(view), temporaryPassword=temporary),
            message="用户已创建",
        )

    @router.put("/users/{user_id}", response_model=Envelope, summary="更新用户")
    async def update_user(
        request: Request,
        user_id: str,
        body: UpdateUserRequest,
        csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    ) -> Envelope:
        """更新角色与禁用状态；禁用/启用都会使旧会话失效。"""
        verify_csrf(request, settings, csrf_cookie)
        actor_id, actor, role = _actor(request)
        view = service.update_user(
            user_id=user_id,
            role=body.role,
            disabled=body.disabled,
            actor=actor,
            actor_role=role,
            actor_id=actor_id,
        )
        return Envelope.success(data=_payload(view), message="用户已更新")

    @router.post(
        "/users/{user_id}/reset-password",
        response_model=Envelope,
        summary="管理员重置口令",
    )
    async def reset_password(
        request: Request,
        user_id: str,
        csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    ) -> Envelope:
        """重置目标用户口令，返回一次性临时口令。"""
        verify_csrf(request, settings, csrf_cookie)
        actor_id, actor, role = _actor(request)
        temporary = service.reset_password(
            user_id=user_id,
            actor=actor,
            actor_role=role,
            actor_id=actor_id,
        )
        return Envelope.success(
            data=ResetPasswordData(temporaryPassword=temporary),
            message="口令已重置，请通知用户首次登录时修改",
        )

    @router.delete("/users/{user_id}", response_model=Envelope, summary="删除用户")
    async def delete_user(
        request: Request,
        user_id: str,
        csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    ) -> Envelope:
        """软删除用户（保留历史与审计追溯）。"""
        verify_csrf(request, settings, csrf_cookie)
        actor_id, actor, role = _actor(request)
        service.delete_user(
            user_id=user_id,
            actor=actor,
            actor_role=role,
            actor_id=actor_id,
        )
        return Envelope.success(message="用户已删除")

    return router
