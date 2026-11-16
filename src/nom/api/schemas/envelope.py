"""统一响应信封（C-API-02）。

所有接口必须返回 ``{code, message, data, request_id}``；``data`` 的具体结构
由各接口的 ``response_model`` 约束，禁止在路由里手写字典拼接（C-API-01）。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from nom.application.context import current_request_id
from nom.application.errors import ErrorCode

__all__ = ["Envelope", "PageData", "VersionedEnvelope"]


class Envelope(BaseModel):
    """统一响应信封。"""

    model_config = ConfigDict(extra="forbid")

    code: int = Field(default=200, description="业务码，取值见架构文档 6.2 错误码表")
    message: str = Field(default="ok", description="面向用户的简要说明")
    data: Any = Field(default=None, description="业务数据；失败时为 null 或校验详情")
    request_id: str = Field(default="", description="请求追踪标识，与服务端日志一致")

    @classmethod
    def success(
        cls,
        data: Any = None,
        message: str = "ok",
        *,
        request_id: str | None = None,
    ) -> Envelope:
        """构造成功信封，默认自动带上当前请求的 ``request_id``。"""
        return cls(
            code=int(ErrorCode.OK),
            message=message,
            data=data,
            request_id=request_id if request_id is not None else current_request_id(),
        )

    @classmethod
    def failure(
        cls,
        code: ErrorCode,
        message: str | None = None,
        data: Any = None,
        *,
        request_id: str | None = None,
    ) -> Envelope:
        """构造失败信封；异常处理器需显式传入 ``request_id``。"""
        return cls(
            code=int(code),
            message=message or code.default_message,
            data=data,
            request_id=request_id if request_id is not None else current_request_id(),
        )


class VersionedEnvelope(Envelope):
    """带契约版本的响应信封（F-DATA-02、ADR-0016 §2）。"""

    api_version: str = Field(default="v1", description="API 主版本")
    schema_version: str = Field(default="1.0", description="响应载荷结构版本")


class PageData(BaseModel):
    """分页数据结构（C-API-03）。"""

    model_config = ConfigDict(extra="forbid")

    items: list[Any] = Field(default_factory=list, description="当前页数据")
    total: int = Field(default=0, ge=0, description="符合条件的数据总数")
    page: int = Field(default=1, ge=1, description="当前页码，从 1 开始")
    page_size: int = Field(default=20, ge=1, le=200, description="每页条数，上限 200")
