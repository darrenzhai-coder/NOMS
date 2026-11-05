"""请求级上下文（纯标准库，无 I/O）。

``request_id`` 通过 ``ContextVar`` 在中间件、日志与异常处理器之间传递，
满足 C-OBS-01「每个请求必须有 request_id 并贯穿日志」。
"""

from __future__ import annotations

from contextvars import ContextVar

__all__ = ["REQUEST_ID_HEADER", "current_request_id", "request_id_var", "set_request_id"]

#: 客户端透传头（C-OBS-01）。
REQUEST_ID_HEADER = "X-Request-ID"

request_id_var: ContextVar[str] = ContextVar("nom_request_id", default="")


def current_request_id() -> str:
    """返回当前请求的 ``request_id``；不在请求上下文中时返回空串。"""
    return request_id_var.get()


def set_request_id(value: str) -> object:
    """设置当前请求的 ``request_id``，返回用于恢复的 token。"""
    return request_id_var.set(value)
