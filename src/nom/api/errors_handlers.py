"""全局异常处理器：未捕获异常统一转信封并转储（C-OBS-04、C-API-02）。"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from nom.api.schemas.envelope import Envelope
from nom.application.context import current_request_id
from nom.application.errors import AppError, ErrorCode

__all__ = ["register_exception_handlers"]

_LOGGER = logging.getLogger("nom.api.error")


def _request_id(request: Request) -> str:
    """从 ``request.state`` 或上下文中取 ``request_id``。

    中间件在异常路径上会先重置上下文变量，因此优先读 ``request.state``，
    确保 500 响应仍带可追溯标识（C-API-02）。
    """
    state_value = getattr(request.state, "request_id", "")
    return str(state_value) if state_value else current_request_id()


def _json(status: int, envelope: Envelope) -> JSONResponse:
    """把信封序列化为 JSON 响应。"""
    return JSONResponse(status_code=status, content=envelope.model_dump(mode="json"))


def _validation_detail(exc: RequestValidationError) -> list[dict[str, Any]]:
    """提取校验错误的位置与说明，避免回传不可序列化的上下文对象。"""
    detail: list[dict[str, Any]] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", ()))
        detail.append(
            {
                "location": location,
                "message": error.get("msg", ""),
                "type": error.get("type", ""),
            }
        )
    return detail


def register_exception_handlers(app: FastAPI) -> None:
    """在应用上注册四类异常处理器。"""

    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        """业务异常：按错误码返回，详情只进日志。"""
        _LOGGER.warning(
            "业务异常",
            extra={"path": request.url.path, "code": int(exc.code), "detail": exc.detail},
        )
        envelope = Envelope.failure(exc.code, exc.message, request_id=_request_id(request))
        return _json(exc.http_status, envelope)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        """请求参数校验失败：HTTP 400 + 参数位置说明。"""
        envelope = Envelope.failure(
            ErrorCode.BAD_REQUEST,
            data=_validation_detail(exc),
            request_id=_request_id(request),
        )
        return _json(int(ErrorCode.BAD_REQUEST), envelope)

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """框架层 HTTP 异常：保留原状态码，消息不暴露内部细节。"""
        try:
            code = ErrorCode(exc.status_code)
        except ValueError:
            code = ErrorCode.INTERNAL if exc.status_code >= 500 else ErrorCode.BAD_REQUEST
        message = code.default_message if exc.status_code in {401, 403, 404} else str(exc.detail)
        envelope = Envelope.failure(code, message, request_id=_request_id(request))
        return _json(exc.status_code, envelope)

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        """未捕获异常：转储堆栈并返回带 request_id 的 500。"""
        _LOGGER.exception("未捕获异常", extra={"path": request.url.path})
        envelope = Envelope.failure(ErrorCode.INTERNAL, request_id=_request_id(request))
        return _json(int(ErrorCode.INTERNAL), envelope)
