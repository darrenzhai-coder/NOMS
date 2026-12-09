"""AI 运维助手路由（F-KB-02、ADR-0021）。

只读接口：不写业务库，仅追加审计；LLM 不可用时返回模板结果。
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from nom.api.schemas.assistant import AssistantChatRequest
from nom.api.schemas.envelope import Envelope
from nom.application.assistant_service import AssistantService
from nom.application.errors import AppError, ErrorCode

__all__ = ["create_assistant_router"]


def create_assistant_router(service: AssistantService) -> APIRouter:
    """创建助手路由（路径自带 ``/api`` 前缀）。"""
    router = APIRouter(tags=["AI 助手"])

    @router.get("/api/assistant/status", response_model=Envelope, summary="助手状态")
    async def assistant_status() -> Envelope:
        """返回启用状态、模型与决策边界。"""
        return Envelope.success(data=service.status(), message="成功")

    @router.get("/api/assistant/context", response_model=Envelope, summary="运维上下文快照")
    async def assistant_context() -> Envelope:
        """返回侧边栏展示用的只读上下文（已脱敏）。"""
        ctx = service.context()
        return Envelope.success(
            data={
                "payload": ctx.to_payload(),
                "digest": ctx.digest_text(),
                "generatedAt": ctx.generated_at.isoformat(),
                "dataSource": ctx.data_source,
            },
            message="成功",
        )

    @router.post("/api/assistant/chat", response_model=Envelope, summary="AI 运维问答")
    async def assistant_chat(body: AssistantChatRequest, request: Request) -> Envelope:
        """问答；结果仅作建议，需人工确认。"""
        if not body.question.strip():
            raise AppError(ErrorCode.BAD_REQUEST, "问题不能为空")
        actor = str(getattr(request.state, "username", "") or "anonymous")
        role = str(getattr(request.state, "role", "") or "viewer")
        request_id = str(getattr(request.state, "request_id", "") or "") or None
        reply = await service.ask(
            body.question,
            actor=actor,
            role=role,
            request_id=request_id,
        )
        return Envelope.success(
            data={
                "answer": reply.answer,
                "mode": reply.mode,
                "status": reply.status,
                "model": reply.model,
                "decisionScope": reply.decision_scope,
                "requiresHumanApproval": reply.requires_human_approval,
                "latencyMs": reply.latency_ms,
                "references": list(reply.references),
                "contextDigest": reply.context_digest,
                "dataSource": reply.data_source,
                "generatedAt": reply.generated_at,
                "degradeReason": reply.degrade_reason,
            },
            message="成功",
        )

    return router
