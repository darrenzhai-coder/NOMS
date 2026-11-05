"""业务错误码与异常（对应架构文档 6.2 错误码表，C-API-02）。"""

from __future__ import annotations

from enum import IntEnum

__all__ = ["AppError", "ErrorCode"]


class ErrorCode(IntEnum):
    """统一错误码；数值即 HTTP 状态码，避免两套编号漂移。"""

    OK = 200
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    CONFLICT = 409
    UNPROCESSABLE = 422
    TOO_MANY_REQUESTS = 429
    INTERNAL = 500
    UNAVAILABLE = 503
    STORAGE_EXHAUSTED = 507

    @property
    def default_message(self) -> str:
        """返回该错误码的标准中文提示。"""
        return _DEFAULT_MESSAGES[self]


_DEFAULT_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.OK: "ok",
    ErrorCode.BAD_REQUEST: "参数错误",
    ErrorCode.UNAUTHORIZED: "未认证",
    ErrorCode.FORBIDDEN: "无权限",
    ErrorCode.NOT_FOUND: "不存在",
    ErrorCode.CONFLICT: "状态冲突",
    ErrorCode.UNPROCESSABLE: "语义校验失败",
    ErrorCode.TOO_MANY_REQUESTS: "请求过频",
    ErrorCode.INTERNAL: "内部错误",
    ErrorCode.UNAVAILABLE: "依赖不可用",
    ErrorCode.STORAGE_EXHAUSTED: "存储不足",
}


class AppError(Exception):
    """带错误码的业务异常，由全局异常处理器转成统一信封。"""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        detail: object = None,
    ) -> None:
        resolved = message or code.default_message
        super().__init__(resolved)
        self.code = code
        self.message = resolved
        self.detail = detail

    @property
    def http_status(self) -> int:
        """返回应使用的 HTTP 状态码。"""
        return int(self.code)

    def __repr__(self) -> str:
        """返回不含敏感详情的调试表示。"""
        return f"AppError(code={int(self.code)}, message={self.message!r})"
