"""认证路由：登录/登出/改密/会话（F-SEC-01/10/11/12，C-SEC-10/11/12）。

会话用签名 Cookie（HMAC-SHA256），无服务端存储；CSRF 对已认证写操作
采用 double-submit（``X-CSRF-Token`` 头 == ``csrf_token`` Cookie）。登录是
建立会话的入口，豁免 CSRF；登录成功后下发 ``csrf_token`` Cookie 供后续写操作。
"""

from __future__ import annotations

import hmac
import logging
from datetime import timedelta

from fastapi import APIRouter, Cookie, Request, Response

from nom.api.schemas.auth import ChangePasswordRequest, LoginData, LoginRequest, UserPayload
from nom.api.schemas.envelope import Envelope
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.domain.auth import (
    PasswordPolicyError,
    SessionClaims,
    derive_session_secret,
    hash_password,
    is_locked,
    parse_session_cookie,
    sign_session_cookie,
    validate_password_strength,
    verify_password,
)
from nom.ports.auth_repository import UserRepository, UserRow
from nom.ports.clock import Clock
from nom.ports.rng import Rng

__all__ = ["create_auth_router"]

_LOGGER = logging.getLogger("nom.api.auth")

_CSRF_COOKIE = "csrf_token"
_CSRF_HEADER = "X-CSRF-Token"
# 用户不存在时用占位盐/哈希做一次等价计算，避免时序泄露用户存在性。
_PLACEHOLDER_SALT = b"\x00" * 32
_PLACEHOLDER_HASH = "0" * 64


def _user_payload(row: UserRow) -> UserPayload:
    """构造前端用户信息。"""
    return UserPayload(
        id=row.id,
        username=row.username,
        role=row.role,
        mustChangePassword=row.is_first_login,
    )


def _cookie_secure(settings: Settings, request: Request) -> bool:
    """按配置决定 Cookie 的 Secure 属性。"""
    mode = settings.auth.cookie_secure
    if mode == "always":
        return True
    if mode == "never":
        return False
    return request.url.scheme == "https"


def _session_secret(settings: Settings) -> bytes:
    """派生会话签名密钥（优先用探针令牌，否则用应用名+版本）。"""
    seed = settings.app.probe_token or f"{settings.app.name}:{settings.app.version}"
    return derive_session_secret(seed)


def _set_session_cookie(
    response: Response,
    settings: Settings,
    request: Request,
    claims: SessionClaims,
    secret: bytes,
) -> None:
    """写入签名会话 Cookie。"""
    response.set_cookie(
        key=settings.auth.cookie_name,
        value=sign_session_cookie(claims, secret),
        max_age=settings.auth.session_timeout_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(settings, request),
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings, request: Request) -> None:
    """删除会话 Cookie。"""
    response.delete_cookie(
        key=settings.auth.cookie_name,
        path="/",
        samesite="lax",
        secure=_cookie_secure(settings, request),
        httponly=True,
    )


def _set_csrf_cookie(response: Response, rng: Rng, settings: Settings, request: Request) -> str:
    """下发 CSRF 令牌 Cookie（前端 JS 可读，httponly=False），返回令牌。"""
    token = rng.token_urlsafe(32)
    response.set_cookie(
        key=_CSRF_COOKIE,
        value=token,
        max_age=settings.auth.session_timeout_minutes * 60,
        httponly=False,
        samesite="lax",
        secure=_cookie_secure(settings, request),
        path="/",
    )
    return token


def _verify_csrf(request: Request, csrf_cookie: str | None) -> None:
    """double-submit 校验：``X-CSRF-Token`` 头须与 ``csrf_token`` Cookie 一致。"""
    header = request.headers.get(_CSRF_HEADER, "")
    if not csrf_cookie or not header:
        raise AppError(ErrorCode.FORBIDDEN, "缺少 CSRF 令牌")
    if not hmac.compare_digest(header, csrf_cookie):
        raise AppError(ErrorCode.FORBIDDEN, "CSRF 令牌不匹配")


def create_auth_router(
    *,
    settings: Settings,
    clock: Clock,
    rng: Rng,
    repository: UserRepository,
) -> APIRouter:
    """创建认证路由（挂载时由 ``app.include_router(prefix="/api")`` 加前缀）。"""
    router = APIRouter(tags=["认证"])
    cookie_name = settings.auth.cookie_name
    secret = _session_secret(settings)
    max_age = settings.auth.session_timeout_minutes * 60

    @router.post("/auth/login", response_model=Envelope, summary="登录")
    async def login(request: Request, response: Response, body: LoginRequest) -> Envelope:
        """校验凭证 → 检查锁定 → 首启改密 → 建立会话。"""
        now = clock.now_utc()
        row = repository.get_user_by_username(body.username)
        if row is None:
            # 用户不存在也做一次等价哈希，避免时序泄露用户存在性。
            verify_password(body.password, _PLACEHOLDER_HASH, _PLACEHOLDER_SALT)
            raise AppError(ErrorCode.UNAUTHORIZED, "用户名或密码错误")
        if is_locked(row.locked_until, now):
            remaining = int((row.locked_until - now).total_seconds() // 60) + 1
            raise AppError(ErrorCode.FORBIDDEN, f"账户已锁定，请约 {remaining} 分钟后再试")
        if not verify_password(body.password, row.password_hash, row.salt_bytes):
            attempts = repository.increment_failed_attempts(row.id, now)
            if attempts >= settings.auth.max_failed_attempts:
                locked_until = now + timedelta(minutes=settings.auth.lockout_minutes)
                repository.set_lockout(row.id, locked_until, now)
            raise AppError(ErrorCode.UNAUTHORIZED, "用户名或密码错误")
        # 首启改密
        if row.is_first_login:
            if body.new_password is None:
                return Envelope.success(
                    data=LoginData(user=_user_payload(row)),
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
            row = repository.get_user_by_id(row.id)
            assert row is not None  # 刚更新过，必然存在
        # 建立会话
        repository.reset_failed_attempts(row.id, now)
        claims = SessionClaims(user_id=row.id, expires_at=int(now.timestamp()) + max_age)
        _set_session_cookie(response, settings, request, claims, secret)
        _set_csrf_cookie(response, rng, settings, request)
        return Envelope.success(data=LoginData(user=_user_payload(row)), message="成功")

    @router.post("/auth/logout", response_model=Envelope, summary="登出")
    async def logout(
        request: Request,
        response: Response,
        csrf_cookie: str | None = Cookie(default=None, alias=_CSRF_COOKIE),
    ) -> Envelope:
        """清除会话 Cookie。"""
        if settings.auth.csrf_enabled:
            _verify_csrf(request, csrf_cookie)
        _clear_session_cookie(response, settings, request)
        response.delete_cookie(key=_CSRF_COOKIE, path="/")
        return Envelope.success(message="成功")

    @router.put("/auth/password", response_model=Envelope, summary="修改口令")
    async def change_password(
        request: Request,
        body: ChangePasswordRequest,
        session: str | None = Cookie(default=None, alias=cookie_name),
        csrf_cookie: str | None = Cookie(default=None, alias=_CSRF_COOKIE),
    ) -> Envelope:
        """校验旧口令 → 更新新口令 → 清除首登标志。"""
        if settings.auth.csrf_enabled:
            _verify_csrf(request, csrf_cookie)
        now = clock.now_utc()
        claims = parse_session_cookie(session or "", secret, now) if session else None
        if claims is None:
            raise AppError(ErrorCode.UNAUTHORIZED, "会话已过期")
        row = repository.get_user_by_id(claims.user_id)
        if row is None:
            raise AppError(ErrorCode.UNAUTHORIZED, "会话无效")
        if not verify_password(body.old_password, row.password_hash, row.salt_bytes):
            raise AppError(ErrorCode.UNAUTHORIZED, "原口令错误")
        try:
            validate_password_strength(body.new_password)
        except PasswordPolicyError as exc:
            raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc
        new_salt = rng.token_bytes(32)
        new_hash = hash_password(body.new_password, new_salt)
        repository.update_password(row.id, new_hash, new_salt.hex(), is_first_login=False, now=now)
        return Envelope.success(message="口令已更新")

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
        if row is None:
            raise AppError(ErrorCode.UNAUTHORIZED, "会话无效")
        return Envelope.success(data=LoginData(user=_user_payload(row)), message="成功")

    return router
