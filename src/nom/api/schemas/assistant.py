"""AI 助手接口请求模型（F-KB-02、ADR-0021）。

``decision_scope`` 由服务端配置决定，不接受客户端覆盖：
客户端无法把 LLM 提升为判定依据（C-AI-12）。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["AssistantChatRequest"]


class AssistantChatRequest(BaseModel):
    """助手问答请求。"""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000, description="运维问题")
    include_context: bool = Field(default=True, description="是否附带运维上下文快照")
