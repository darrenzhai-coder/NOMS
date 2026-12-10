"""路由级 RBAC 中间件（F-SYS-07、ADR-0014）。

集中式校验：未认证 API 返回 401、受保护页面 302 到登录页；
越权返回 403 并写审计。策略本身是纯函数（``nom.domain.authz``）。
"""

from __future__ import annotations

import json
import logging
from urllib.parse import quote

from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from nom.api.schemas.envelope import Envelope
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.context import REQUEST_ID_HEADER
from nom.application.errors import AppError, ErrorCode
from nom.application.session_secret import resolve_session_secret
from nom.domain.audit import AuditAction, AuditResult
from nom.domain.auth import SessionClaims, derive_session_secret, parse_session_cookie
from nom.domain.authz import Permission, Role, has_permission, parse_role, required_permission
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock

__all__ = ["RbacMiddleware", "session_secret"]

_LOGGER = logging.getLogger("nom.api.security")


def session_secret(settings: Settings) -> bytes:
    """派生会话签名密钥（与认证路由、页面路由保持同一实现）。"""
    return derive_session_secret(resolve_session_secret(settings))


def _request_id(request: Request) -> str:
    """优先取中间件写入的 ``request_id``。"""
    value = getattr(request.state, "request_id", "")
    return str(value) if value else request.headers.get(REQUEST_ID_HEADER, "")


def _json_response(status: int, envelope: Envelope) -> JSONResponse:
    """返回统一信封 JSON。"""
    return JSONResponse(status_code=status, content=envelope.model_dump(mode="json"))


class RbacMiddleware(BaseHTTPMiddleware):
    """按角色权限矩阵校验页面与 API 请求。"""

    def __init__(
        self,
        app: object,
        *,
        settings: Settings,
        repository: UserRepository,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._settings = settings
        self._repository = repository
        self._clock = clock
        self._audit = audit
        self._secret = session_secret(settings)

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        """执行认证与授权；豁免路径直接放行。"""
        required = required_permission(request.method, request.url.path)
        if required is None:
            return await call_next(request)

        claims = self._parse_session(request)
        row = self._repository.get_user_by_id(claims.user_id) if claims else None
        # 会话版本不匹配、账号被禁用或软删 → 旧会话立即失效（F-SYS-08）。
        if (
            claims is None
            or row is None
            or not row.is_active
            or row.session_version != claims.session_version
        ):
            return self._unauthorized(request)

        role = parse_role(row.role)
        request.state.user_id = row.id
        request.state.username = row.username
        request.state.role = role.value

        if required == Permission.AUTHENTICATED or has_permission(role, required):
            return await call_next(request)

        return self._forbidden(request, row.username, role)

    # -- 会话 ----------------------------------------------------------
    def _parse_session(self, request: Request) -> SessionClaims | None:
        """解析签名会话 Cookie；无效返回 ``None``。"""
        cookie = request.cookies.get(self._settings.auth.cookie_name)
        if not cookie:
            return None
        return parse_session_cookie(cookie, self._secret, self._clock.now_utc())

    # -- 响应 ----------------------------------------------------------
    def _unauthorized(self, request: Request) -> Response:
        """未认证：API 返回 401，页面重定向登录页。"""
        if request.url.path.startswith("/api/"):
            envelope = Envelope.failure(ErrorCode.UNAUTHORIZED, request_id=_request_id(request))
            return _json_response(int(ErrorCode.UNAUTHORIZED), envelope)
        target = f"/login?next={quote(request.url.path)}"
        return RedirectResponse(url=target, status_code=302)

    def _forbidden(self, request: Request, actor: str, role: Role) -> Response:
        """越权：写审计并返回 403。"""
        if self._audit is not None:
            detail = json.dumps({"method": request.method}, ensure_ascii=False)
            try:
                self._audit.record(
                    action=AuditAction.ACCESS_DENIED,
                    actor=actor,
                    role=role.value,
                    target_type="route",
                    target_id=request.url.path,
                    result=AuditResult.DENIED,
                    detail_json=detail,
                )
            except AppError as exc:
                envelope = Envelope.failure(exc.code, exc.message, request_id=_request_id(request))
                return _json_response(exc.http_status, envelope)
            except Exception:  # noqa: BLE001 - 审计失败不得把 403 变成 500
                _LOGGER.exception("越权审计写入失败：path=%s", request.url.path)

        if request.url.path.startswith("/api/"):
            envelope = Envelope.failure(ErrorCode.FORBIDDEN, request_id=_request_id(request))
            return _json_response(int(ErrorCode.FORBIDDEN), envelope)
        return PlainTextResponse("无权限访问该页面", status_code=int(ErrorCode.FORBIDDEN))
