"""CSRF double-submit 校验（C-SEC-11）。

写操作要求 ``X-CSRF-Token`` 请求头与 ``csrf_token`` Cookie 一致；
读操作与登录入口不校验。集中实现避免各路由重复。
"""

from __future__ import annotations

import hmac

from starlette.requests import Request

from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode

__all__ = ["CSRF_COOKIE", "CSRF_HEADER", "verify_csrf"]

CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"


def verify_csrf(request: Request, settings: Settings, csrf_cookie: str | None) -> None:
    """校验 double-submit 令牌；未启用 CSRF 时直接放行。"""
    if not settings.auth.csrf_enabled:
        return
    header = request.headers.get(CSRF_HEADER, "")
    if not csrf_cookie or not header:
        raise AppError(ErrorCode.FORBIDDEN, "缺少 CSRF 令牌")
    if not hmac.compare_digest(header, csrf_cookie):
        raise AppError(ErrorCode.FORBIDDEN, "CSRF 令牌不匹配")
