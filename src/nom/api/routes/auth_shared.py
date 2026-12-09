"""认证路由共享的会话、口令与审计辅助。

从 ``routes/auth.py`` 抽出，供 ``PUT /auth/password`` 与契约端点
``POST /auth/change-password`` 复用同一校验与审计逻辑，避免两份实现漂移。
"""

from __future__ import annotations

import json

from fastapi import Request, Response

from nom.api.csrf import CSRF_COOKIE, verify_csrf
from nom.api.schemas.auth import ChangePasswordRequest, UserPayload
from nom.api.schemas.envelope import Envelope
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.domain.audit import AuditAction, AuditResult
from nom.domain.auth import (
    PasswordPolicyError,
    SessionClaims,
    hash_password,
    parse_session_cookie,
    sign_session_cookie,
    validate_password_strength,
    verify_password,
)
from nom.ports.auth_repository import UserRepository, UserRow
from nom.ports.clock import Clock
from nom.ports.rng import Rng

__all__ = [
    "change_password",
    "clear_session_cookie",
    "cookie_secure",
    "set_csrf_cookie",
    "set_session_cookie",
    "user_payload",
]


def user_payload(row: UserRow) -> UserPayload:
    """构造前端用户信息。"""
    return UserPayload(
        id=row.id,
        username=row.username,
        role=row.role,
        mustChangePassword=row.is_first_login,
    )


def cookie_secure(settings: Settings, request: Request) -> bool:
    """按配置决定 Cookie 的 Secure 属性。"""
    mode = settings.auth.cookie_secure
    if mode == "always":
        return True
    if mode == "never":
        return False
    return request.url.scheme == "https"


def set_session_cookie(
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
        secure=cookie_secure(settings, request),
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings, request: Request) -> None:
    """删除会话 Cookie。"""
    response.delete_cookie(
        key=settings.auth.cookie_name,
        path="/",
        samesite="lax",
        secure=cookie_secure(settings, request),
        httponly=True,
    )


def set_csrf_cookie(response: Response, rng: Rng, settings: Settings, request: Request) -> str:
    """下发 CSRF 令牌 Cookie（前端 JS 可读，httponly=False），返回令牌。"""
    token = rng.token_urlsafe(32)
    response.set_cookie(
        key=CSRF_COOKIE,
        value=token,
        max_age=settings.auth.session_timeout_minutes * 60,
        httponly=False,
        samesite="lax",
        secure=cookie_secure(settings, request),
        path="/",
    )
    return token


def _record(
    audit: AuditService | None,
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


def change_password(
    *,
    request: Request,
    response: Response,
    body: ChangePasswordRequest,
    settings: Settings,
    clock: Clock,
    rng: Rng,
    repository: UserRepository,
    audit: AuditService | None,
    session_cookie: str | None,
    csrf_cookie: str | None,
    cookie_name: str,
    secret: bytes,
    max_age: int,
) -> Envelope:
    """校验旧口令 → 更新新口令 → 清除首登标志 → 刷新本机会话。"""
    del cookie_name  # 会话 Cookie 名由 settings.auth.cookie_name 统一提供
    verify_csrf(request, settings, csrf_cookie)
    now = clock.now_utc()
    claims = parse_session_cookie(session_cookie or "", secret, now) if session_cookie else None
    if claims is None:
        raise AppError(ErrorCode.UNAUTHORIZED, "会话已过期")
    row = repository.get_user_by_id(claims.user_id)
    if row is None or not row.is_active or row.session_version != claims.session_version:
        raise AppError(ErrorCode.UNAUTHORIZED, "会话无效")
    if not verify_password(body.old_password, row.password_hash, row.salt_bytes):
        _record(
            audit,
            AuditAction.AUTH_PASSWORD_CHANGE,
            actor=row.username,
            role=row.role,
            target_type="user",
            target_id=row.id,
            result=AuditResult.FAILURE,
            detail={"reason": "bad_old_password"},
        )
        raise AppError(ErrorCode.UNAUTHORIZED, "原口令错误")
    try:
        validate_password_strength(body.new_password)
    except PasswordPolicyError as exc:
        raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc
    new_salt = rng.token_bytes(32)
    new_hash = hash_password(body.new_password, new_salt)
    repository.update_password(row.id, new_hash, new_salt.hex(), is_first_login=False, now=now)
    refreshed = repository.get_user_by_id(row.id)
    if refreshed is not None:
        # 改密会递增会话版本；为当前操作者刷新 Cookie，其他会话保持失效。
        set_session_cookie(
            response,
            settings,
            request,
            SessionClaims(
                user_id=refreshed.id,
                expires_at=int(now.timestamp()) + max_age,
                session_version=refreshed.session_version,
            ),
            secret,
        )
    _record(
        audit,
        AuditAction.AUTH_PASSWORD_CHANGE,
        actor=row.username,
        role=row.role,
        target_type="user",
        target_id=row.id,
    )
    return Envelope.success(message="口令已更新")
