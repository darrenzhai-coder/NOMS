"""主文档 §6.3 契约补充认证端点。

- ``GET /api/auth/me``：复用签名会话校验，未登录/会话失效返回 401；
- ``POST /api/auth/change-password``：复用 ``PUT /api/auth/password`` 的
  旧口令校验、口令策略、会话刷新与审计逻辑，并要求 CSRF double-submit。
"""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Request, Response

from nom.api.csrf import CSRF_COOKIE
from nom.api.routes.auth_shared import change_password, user_payload
from nom.api.schemas.auth import ChangePasswordRequest, LoginData
from nom.api.schemas.envelope import Envelope
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.domain.auth import parse_session_cookie
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock
from nom.ports.rng import Rng

__all__ = ["register_auth_ext_routes"]


def register_auth_ext_routes(
    router: APIRouter,
    *,
    settings: Settings,
    clock: Clock,
    rng: Rng,
    repository: UserRepository,
    audit: AuditService | None,
    cookie_name: str,
    secret: bytes,
    max_age: int,
) -> None:
    """注册契约认证端点（router 已由 ``/api`` 前缀挂载）。"""

    @router.get("/auth/me", response_model=Envelope, summary="当前用户")
    async def current_user(
        session: str | None = Cookie(default=None, alias=cookie_name),
    ) -> Envelope:
        """返回当前登录用户信息；未登录返回 401。"""
        now = clock.now_utc()
        claims = parse_session_cookie(session or "", secret, now) if session else None
        if claims is None:
            raise AppError(ErrorCode.UNAUTHORIZED, "未登录或会话已过期")
        row = repository.get_user_by_id(claims.user_id)
        if row is None or not row.is_active or row.session_version != claims.session_version:
            raise AppError(ErrorCode.UNAUTHORIZED, "会话无效")
        return Envelope.success(data=LoginData(user=user_payload(row)), message="成功")

    @router.post(
        "/auth/change-password",
        response_model=Envelope,
        summary="修改口令（契约）",
    )
    async def change_password_endpoint(
        request: Request,
        response: Response,
        body: ChangePasswordRequest,
        session: str | None = Cookie(default=None, alias=cookie_name),
        csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    ) -> Envelope:
        """旧口令错误 401，策略不符 400，成功返回 ``data=null``。"""
        return change_password(
            request=request,
            response=response,
            body=body,
            settings=settings,
            clock=clock,
            rng=rng,
            repository=repository,
            audit=audit,
            session_cookie=session,
            csrf_cookie=csrf_cookie,
            cookie_name=cookie_name,
            secret=secret,
            max_age=max_age,
        )
