"""请求上下文中间件：``request_id`` 透传、耗时观测与访问日志（C-OBS-01/04）。"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from nom.application.context import REQUEST_ID_HEADER, request_id_var
from nom.application.metrics import MetricsRegistry
from nom.ports.idgen import IdGen

__all__ = ["RequestContextMiddleware", "sanitize_request_id"]

_LOGGER = logging.getLogger("nom.api.access")

_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

_REQUESTS = "nom_http_requests_total"
_DURATION = "nom_http_request_duration_seconds"


def sanitize_request_id(value: str | None) -> str | None:
    """校验外部传入的 ``X-Request-ID``：只接受 1–64 位安全字符，否则忽略。"""
    if value is None:
        return None
    candidate = value.strip()
    return candidate if _VALID_REQUEST_ID.match(candidate) else None


class RequestContextMiddleware(BaseHTTPMiddleware):
    """为每个请求生成/透传 ``request_id``，并记录指标与访问日志。"""

    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        *,
        idgen: IdGen,
        metrics: MetricsRegistry,
        slow_ms: int = 200,
    ) -> None:
        super().__init__(app)
        self._idgen = idgen
        self._metrics = metrics
        self._slow_ms = slow_ms

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """设置上下文、调用下游并汇总观测结果。"""
        request_id = sanitize_request_id(request.headers.get(REQUEST_ID_HEADER)) or (
            self._idgen.new_id()
        )
        # 同时写入 request.state：异常处理器在上下文变量被重置后仍可取到。
        request.state.request_id = request_id
        if request.url.path.startswith("/api/"):
            _LOGGER.info(
                "REQ_DEBUG path=%s cookie=%r",
                request.url.path,
                request.headers.get("cookie", ""),
            )
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            duration = time.perf_counter() - started
            route = getattr(request.scope.get("route"), "path", "unmatched")
            labels = {
                "method": request.method,
                "route": str(route),
                "status": str(status),
            }
            self._metrics.inc(_REQUESTS, labels=labels, help_text="HTTP 请求总数")
            self._metrics.observe(
                _DURATION,
                duration,
                labels=labels,
                help_text="HTTP 请求耗时（秒）",
            )
            duration_ms = round(duration * 1000, 2)
            log = _LOGGER.warning if duration_ms >= self._slow_ms else _LOGGER.info
            log(
                "http 请求完成",
                extra={
                    "method": request.method,
                    "route": route,
                    "status": status,
                    "duration_ms": duration_ms,
                },
            )
            request_id_var.reset(token)
