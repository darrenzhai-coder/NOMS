"""鸿蒙联调契约接口的请求模型（主文档 §6.3）。

统一信封与分页口径见 ``nom.api.schemas.envelope``；此处只声明请求体，
响应数据由路由以契约字段组装。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "ChatRequest",
    "DiagnosisRunRequest",
    "KbSearchRequest",
    "WarningHandleRequest",
]

_VALID_HANDLE_ACTIONS = ("acknowledge", "resolve", "silence")


class DiagnosisRunRequest(BaseModel):
    """诊断运行请求（契约字段名保持 snake_case）。"""

    model_config = ConfigDict(extra="forbid")

    equipment_id: str = Field(min_length=1, max_length=64, description="设备编号")


class WarningHandleRequest(BaseModel):
    """预警处理请求。

    ``action`` 使用 ``str`` 而非 ``Literal``：契约要求非法 action 返回 409，
    由路由显式判定，避免 Pydantic 先返回 400。
    """

    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1, max_length=32, description="处理动作")
    comment: str = Field(default="", max_length=500, description="处理说明")
    operator: str = Field(default="", max_length=64, description="操作人标识")


class KbSearchRequest(BaseModel):
    """知识库检索请求。"""

    model_config = ConfigDict(extra="forbid")

    keyword: str = Field(min_length=1, max_length=100, description="检索关键词")
    category: str | None = Field(default=None, max_length=32, description="分类过滤")
    page: int = Field(default=1, ge=1, description="页码，从 1 开始")
    page_size: int = Field(default=20, ge=1, le=200, description="每页条数，上限 200")


class ChatRequest(BaseModel):
    """问答请求。"""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500, description="问题")
