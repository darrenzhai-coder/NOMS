"""知识库检索与模板化问答契约端点（主文档 §6.3）。

只做检索与模板拼装：不接入 LLM，不参与故障判定与健康评分（AC-KB-01）。
无命中时返回空列表或 ``no_evidence``，不报错、不编造依据。
权限过滤在 ``nom.application.kb_service`` 统一裁决；路由只做序列化。
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from nom.api.schemas.envelope import Envelope
from nom.api.schemas.harmony import ChatRequest, KbSearchRequest
from nom.application.kb_service import KbService
from nom.ports.kb_repository import KbDoc

__all__ = ["create_kb_router"]

_DEFAULT_ROLE = "viewer"
_ENTRY_SNIPPET_CHARS = 120


def _role(request: Request) -> str:
    """取 RBAC 中间件写入的角色；最小应用未启用认证时退化为只读角色。"""
    value = getattr(request.state, "role", "")
    return str(value) if value else _DEFAULT_ROLE


def _item(doc: KbDoc, snippet: str) -> dict[str, object]:
    """统一条目序列化（兼容既有字段并补充检索元数据）。"""
    return {
        "id": doc.id,
        "title": doc.title,
        "category": doc.category,
        "snippet": snippet,
        "updatedAt": doc.updated_at,
        "content": doc.text,
        "docId": doc.doc_id,
        "section": doc.section,
        "classification": doc.classification,
        "ingestMode": doc.ingest_mode,
        "page": doc.page,
    }


def create_kb_router(service: KbService | None = None) -> APIRouter:
    """创建知识库路由（路径不带 ``/api`` 前缀）。

    ``service`` 未注入时退化为内置演示条目，保证最小只读应用可调用。
    """
    kb_service = service or KbService()
    router = APIRouter(tags=["知识库"])

    @router.post("/kb/search", response_model=Envelope, summary="知识库检索")
    async def kb_search(body: KbSearchRequest, request: Request) -> Envelope:
        """按关键词与分类检索；无命中严格返回空列表与 0。"""
        result = kb_service.search(
            body.keyword,
            category=body.category,
            page=body.page,
            page_size=body.page_size,
            role=_role(request),
        )
        if not result.hits:
            return Envelope.success(data={"items": [], "total": 0}, message="成功")
        return Envelope.success(
            data={
                "items": [_item(hit.doc, hit.snippet) for hit in result.hits],
                "total": result.total,
            },
            message="成功",
        )

    @router.get("/kb/entries", response_model=Envelope, summary="知识库条目")
    async def kb_entries(
        request: Request,
        category: str | None = Query(None, description="分类过滤"),
    ) -> Envelope:
        """返回条目数组（可按分类过滤）。"""
        entries = kb_service.list_entries(category=category, role=_role(request))
        return Envelope.success(
            data=[_item(doc, doc.text[:_ENTRY_SNIPPET_CHARS]) for doc in entries],
            message="成功",
        )

    @router.post("/chat", response_model=Envelope, summary="运维知识问答（模板）")
    async def chat(body: ChatRequest, request: Request) -> Envelope:
        """模板化回答；无依据时返回 ``no_evidence``，不编造结论。"""
        result = kb_service.answer(body.question, role=_role(request))
        return Envelope.success(
            data={
                "question": body.question,
                "answer": result.answer,
                "references": list(result.references),
                "status": result.status,
            },
            message="成功",
        )

    return router
