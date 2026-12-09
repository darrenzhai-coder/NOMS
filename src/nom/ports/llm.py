"""LLM 表述层端口（F-KB-02、ADR-0021、C-AI-12）。

约束：
- 仅允许用于**文字表述与建议**，不得参与故障判定、健康评分、RUL、预警分级；
- 业务代码不得直接 import 具体适配器，必须经本端口注入；
- 离线形态下该端口为 ``None``，调用方必须走模板降级。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

__all__ = [
    "LlmError",
    "LlmMessage",
    "LlmPort",
    "LlmResponse",
]


@dataclass(frozen=True, slots=True)
class LlmMessage:
    """一条对话消息（``role`` ∈ system/user/assistant）。"""

    role: str
    content: str


@dataclass(frozen=True, slots=True)
class LlmResponse:
    """LLM 返回结果（已计算摘要哈希，便于审计）。"""

    text: str
    model: str
    prompt_sha256: str
    response_sha256: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LlmError(RuntimeError):
    """LLM 调用失败；``kind`` 用于审计与降级判定。"""

    __slots__ = ("kind",)

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@runtime_checkable
class LlmPort(Protocol):
    """LLM 客户端端口。"""

    @property
    def model(self) -> str: ...

    async def complete(
        self,
        messages: tuple[LlmMessage, ...],
        *,
        max_tokens: int,
        timeout_ms: int,
    ) -> LlmResponse: ...
