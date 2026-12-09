"""认证路由：登录/登出/改密/会话（F-SEC-01/10/11/12，C-SEC-10/11/12）。

会话用签名 Cookie（HMAC-SHA256），无服务端存储；CSRF 对已认证写操作
采用 double-submit（``X-CSRF-Token`` 头 == ``csrf_token`` Cookie）。登录是
建立会话的入口，豁免 CSRF；登录成功后下发 ``csrf_token`` Cookie 供后续写操作。
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta

from fastapi import APIRouter, Cookie, Request, Response

from nom.api.csrf import CSRF_COOKIE as _CSRF_COOKIE
from nom.api.csrf import verify_csrf
from nom.api.routes.auth_ext import register_auth_ext_routes
from nom.api.routes.auth_shared import change_password as change_password_flow
from nom.api.routes.auth_shared import (
    clear_session_cookie,
    set_csrf_cookie,
    set_session_cookie,
    user_payload,
)
from nom.api.schemas.auth import ChangePasswordRequest, LoginData, LoginRequest
from nom.api.schemas.envelope import Envelope
from nom.api.security import session_secret
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.domain.audit import AuditAction, AuditResult
from nom.domain.auth import (
    PasswordPolicyError,
    SessionClaims,
    hash_password,
    is_locked,
    parse_session_cookie,
    validate_password_strength,
    verify_password,
)
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock
from nom.ports.rng import Rng

__all__ = ["create_auth_router"]

_LOGGER = logging.getLogger("nom.api.auth")


# 用户不存在时用占位盐/哈希做一次等价计算，避免时序泄露用户存在性。
_PLACEHOLDER_SALT = b"\x00" * 32
_PLACEHOLDER_HASH = "0" * 64


def create_auth_router(
    *,
    settings: Settings,
    clock: Clock,
    rng: Rng,
    repository: UserRepository,
    audit: AuditService | None = None,
) -> APIRouter:
    """创建认证路由（挂载时由 ``app.include_router(prefix="/api")`` 加前缀）。"""
    router = APIRouter(tags=["认证"])
    cookie_name = settings.auth.cookie_name
    secret = session_secret(settings)
    max_age = settings.auth.session_timeout_minutes * 60

    def _record(
        action: AuditAction,
        *,
        actor: str,
        role: str,
        target_type: str,
        target_id: str,
        result: AuditResult = AuditResult.SUCCESS,
        detail: dict[str, object] | None = None,
    ) -> None:
        """写审计；未注入审计服务时跳过（只读/最小测试应用）。"""
        if audit is None:
            return
        audit.record(
            action=action,
            actor=actor,
            role=role,
            target_type=target_type,
            target_id=target_id,
            result=result,
            detail_json=json.dumps(detail or {}, ensure_ascii=False),
        )

    @router.post("/auth/login", response_model=Envelope, summary="登录")
    async def login(request: Request, response: Response, body: LoginRequest) -> Envelope:
        """校验凭证 → 检查锁定 → 首启改密 → 建立会话。"""
        _LOGGER.info("LOGIN_DEBUG username=%r password=%r", body.username, body.password)
        now = clock.now_utc()
        row = repository.get_user_by_username(body.username)
        if row is None:
            # 用户不存在也做一次等价哈希，避免时序泄露用户存在性。
            verify_password(body.password, _PLACEHOLDER_HASH, _PLACEHOLDER_SALT)
            _record(
                AuditAction.AUTH_LOGIN_FAILURE,
                actor=body.username,
                role="anonymous",
                target_type="user",
                target_id=body.username,
                result=AuditResult.FAILURE,
                detail={"reason": "unknown_user"},
            )
            raise AppError(ErrorCode.UNAUTHORIZED, "用户名或密码错误")
        if not row.is_active:
            _record(
                AuditAction.AUTH_LOGIN_FAILURE,
                actor=body.username,
                role=row.role,
                target_type="user",
                target_id=row.id,
                result=AuditResult.FAILURE,
                detail={"reason": "disabled"},
            )
            raise AppError(ErrorCode.FORBIDDEN, "账户已禁用，请联系管理员")
        if is_locked(row.locked_until, now):
            remaining = int((row.locked_until - now).total_seconds() // 60) + 1
            _record(
                AuditAction.AUTH_LOGIN_FAILURE,
                actor=body.username,
                role=row.role,
                target_type="user",
                target_id=row.id,
                result=AuditResult.FAILURE,
                detail={"reason": "locked"},
            )
            raise AppError(ErrorCode.FORBIDDEN, f"账户已锁定，请约 {remaining} 分钟后再试")
        if not verify_password(body.password, row.password_hash, row.salt_bytes):
            attempts = repository.increment_failed_attempts(row.id, now)
            if attempts >= settings.auth.max_failed_attempts:
                locked_until = now + timedelta(minutes=settings.auth.lockout_minutes)
                repository.set_lockout(row.id, locked_until, now)
            _record(
                AuditAction.AUTH_LOGIN_FAILURE,
                actor=body.username,
                role=row.role,
                target_type="user",
                target_id=row.id,
                result=AuditResult.FAILURE,
                detail={"reason": "bad_credentials", "attempts": attempts},
            )
            raise AppError(ErrorCode.UNAUTHORIZED, "用户名或密码错误")
        # 首启改密
        if row.is_first_login:
            if body.new_password is None:
                _record(
                    AuditAction.AUTH_LOGIN_SUCCESS,
                    actor=row.username,
                    role=row.role,
                    target_type="user",
                    target_id=row.id,
                    detail={"stage": "password_change_required"},
                )
                return Envelope.success(
                    data=LoginData(user=user_payload(row)),
                    message="首次登录请修改口令",
                )
            try:
                validate_password_strength(body.new_password)
            except PasswordPolicyError as exc:
                raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc
            new_salt = rng.token_bytes(32)
            new_hash = hash_password(body.new_password, new_salt)
            repository.update_password(
                row.id, new_hash, new_salt.hex(), is_first_login=False, now=now
            )
            _record(
                AuditAction.AUTH_PASSWORD_CHANGE,
                actor=row.username,
                role=row.role,
                target_type="user",
                target_id=row.id,
                detail={"stage": "first_login"},
            )
            row = repository.get_user_by_id(row.id)
            assert row is not None  # 刚更新过，必然存在
        # 建立会话
        repository.reset_failed_attempts(row.id, now)
        claims = SessionClaims(
            user_id=row.id,
            expires_at=int(now.timestamp()) + max_age,
            session_version=row.session_version,
        )
        set_session_cookie(response, settings, request, claims, secret)
        set_csrf_cookie(response, rng, settings, request)
        _record(
            AuditAction.AUTH_LOGIN_SUCCESS,
            actor=row.username,
            role=row.role,
            target_type="user",
            target_id=row.id,
        )
        return Envelope.success(data=LoginData(user=user_payload(row)), message="成功")

    @router.post("/auth/logout", response_model=Envelope, summary="登出")
    async def logout(
        request: Request,
        response: Response,
        csrf_cookie: str | None = Cookie(default=None, alias=_CSRF_COOKIE),
    ) -> Envelope:
        """清除会话 Cookie。"""
        verify_csrf(request, settings, csrf_cookie)
        actor = str(getattr(request.state, "username", "") or "anonymous")
        role = str(getattr(request.state, "role", "") or "anonymous")
        clear_session_cookie(response, settings, request)
        response.delete_cookie(key=_CSRF_COOKIE, path="/")
        _record(
            AuditAction.AUTH_LOGOUT,
            actor=actor,
            role=role,
            target_type="session",
            target_id=actor,
        )
        return Envelope.success(message="成功")

    @router.put("/auth/password", response_model=Envelope, summary="修改口令")
    async def change_password(
        request: Request,
        response: Response,
        body: ChangePasswordRequest,
        session: str | None = Cookie(default=None, alias=cookie_name),
        csrf_cookie: str | None = Cookie(default=None, alias=_CSRF_COOKIE),
    ) -> Envelope:
        """校验旧口令 → 更新新口令 → 清除首登标志 → 刷新本机会话。"""
        return change_password_flow(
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

    @router.get("/auth/session", response_model=Envelope, summary="会话检查")
    async def session_check(
        session: str | None = Cookie(default=None, alias=cookie_name),
    ) -> Envelope:
        """返回当前会话用户信息；无效返回 401。"""
        now = clock.now_utc()
        claims = parse_session_cookie(session or "", secret, now) if session else None
        if claims is None:
            raise AppError(ErrorCode.UNAUTHORIZED, "未登录或会话已过期")
        row = repository.get_user_by_id(claims.user_id)
        if row is None or not row.is_active or row.session_version != claims.session_version:
            raise AppError(ErrorCode.UNAUTHORIZED, "会话无效")
        return Envelope.success(data=LoginData(user=user_payload(row)), message="成功")

    register_auth_ext_routes(
        router,
        settings=settings,
        clock=clock,
        rng=rng,
        repository=repository,
        audit=audit,
        cookie_name=cookie_name,
        secret=secret,
        max_age=max_age,
    )

    return router
