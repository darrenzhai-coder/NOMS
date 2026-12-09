"""知识库检索服务（主文档 §6.3、AC-KB-01）。

职责边界：
- 只做检索与模板拼装，**不接入 LLM**，不参与故障判定与健康评分；
- 权限裁决集中在本层：``classification`` 为空按受限（仅 admin）、
  ``ingest_mode=dev`` 仅当 ``kb.dev_mode`` 打开时返回、``view_roles`` 非
  ``all`` 时按角色匹配；
- 真实索引与内置演示条目合并去重；关键词为空或全未命中返回空。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from nom.application.kb_demo import (
    ChatAnswer,
    KbEntry,
    all_entries,
    answer_question,
    search_entries,
)
from nom.ports.kb_repository import KbDoc, KbHit, KbRepository

__all__ = ["KbSearchResult", "KbService"]

_MAX_PAGE_SIZE = 200
_REPO_LIMIT = 500
_ADMIN_ROLE = "admin"
_DEMO_CLASSIFICATION = "public"
_DEMO_INGEST_MODE = "demo"

_LOGGER = logging.getLogger("nom.application.kb_service")


@dataclass(frozen=True, slots=True)
class KbSearchResult:
    """检索结果：当前页命中 + 命中总数（``total`` 为过滤后全量）。"""

    hits: tuple[KbHit, ...]
    total: int


def _demo_doc(entry: KbEntry) -> KbDoc:
    """演示条目转统一条目模型：显式定级为公开，不受受限规则影响。"""
    return KbDoc(
        id=entry.id,
        doc_id=entry.id,
        title=entry.title,
        section="",
        category=entry.category,
        text=entry.content,
        updated_at=entry.updated_at,
        classification=_DEMO_CLASSIFICATION,
        view_roles=("all",),
        ingest_mode=_DEMO_INGEST_MODE,
        page=None,
        status="published",
    )


class KbService:
    """组合真实索引与演示条目的检索服务。"""

    def __init__(
        self,
        *,
        repository: KbRepository | None = None,
        include_demo: bool = True,
        dev_mode: bool = True,
        rebuild_enabled: bool = True,
    ) -> None:
        self._repository = repository
        self._include_demo = include_demo
        self._dev_mode = dev_mode
        self._rebuild_enabled = rebuild_enabled
        self._prepared = False

    def _prepare(self) -> None:
        """首次检索前检查索引是否落后于清单（失败降级为只读检索）。

        ``rebuild_enabled=False`` 用于多服务模式的 api 进程：该进程不得写盘
        （ADR-0006 D-03），索引重建由单进程 serve 或离线作业承担。
        """
        if self._prepared:
            return
        self._prepared = True
        if self._repository is None or not self._rebuild_enabled:
            return
        try:
            self._repository.rebuild_if_stale()
        except Exception:  # noqa: BLE001 - 重建失败不得影响检索可用性
            _LOGGER.exception("知识库索引重建失败，继续使用既有索引")

    # -- 检索 ----------------------------------------------------------
    def search(
        self,
        keyword: str,
        *,
        category: str | None = None,
        page: int = 1,
        page_size: int = 20,
        role: str = "viewer",
    ) -> KbSearchResult:
        """按关键词与分类检索；空关键词返回空结果。"""
        needle = keyword.strip()
        if not needle:
            return KbSearchResult(hits=(), total=0)
        self._prepare()

        merged: list[KbHit] = []
        seen: set[str] = set()
        if self._repository is not None:
            for hit in self._repository.search(needle, limit=_REPO_LIMIT):
                if not self._accept(hit.doc, category, role, seen):
                    continue
                seen.add(hit.doc.id)
                merged.append(hit)

        if self._include_demo:
            demo_hits, _ = search_entries(
                needle,
                category=category,
                page=1,
                page_size=_MAX_PAGE_SIZE,
            )
            for entry, snippet in demo_hits:
                doc = _demo_doc(entry)
                if not self._accept(doc, category, role, seen):
                    continue
                seen.add(doc.id)
                merged.append(KbHit(doc=doc, snippet=snippet))

        total = len(merged)
        size = min(max(1, page_size), _MAX_PAGE_SIZE)
        start = max(0, (max(1, page) - 1) * size)
        return KbSearchResult(hits=tuple(merged[start : start + size]), total=total)

    # -- 条目列表 ------------------------------------------------------
    def list_entries(
        self,
        *,
        category: str | None = None,
        role: str = "viewer",
    ) -> tuple[KbDoc, ...]:
        """返回合并后的条目列表（同 ``id`` 去重）。"""
        self._prepare()
        merged: list[KbDoc] = []
        seen: set[str] = set()
        if self._repository is not None:
            for doc in self._repository.list_entries(limit=_REPO_LIMIT):
                if not self._accept(doc, category, role, seen):
                    continue
                seen.add(doc.id)
                merged.append(doc)

        if self._include_demo:
            for entry in all_entries(category):
                doc = _demo_doc(entry)
                if not self._accept(doc, category, role, seen):
                    continue
                seen.add(doc.id)
                merged.append(doc)
        return tuple(merged)

    # -- 模板化问答 ----------------------------------------------------
    def answer(self, question: str, *, role: str = "viewer") -> ChatAnswer:
        """模板化回答：演示条目优先，其次真实索引；无依据返回 ``no_evidence``。

        不使用 LLM，不输出故障判定结论。
        """
        demo = answer_question(question)
        if demo.status == "template":
            return demo

        result = self.search(question, page=1, page_size=3, role=role)
        if not result.hits:
            return demo

        primary = result.hits[0].doc
        references = tuple(hit.doc.title for hit in result.hits)
        answer = (
            f"依据知识库《{primary.title}》：{primary.text}"
            " 以上为模板化检索结果，仅作辅助参考，不构成故障判定；"
            "涉及保护、联锁或运行操作时，请由值长/运行人员按正式规程确认。"
        )
        return ChatAnswer(answer=answer, references=references, status="template")

    # -- 权限过滤 ------------------------------------------------------
    def _accept(
        self,
        doc: KbDoc,
        category: str | None,
        role: str,
        seen: set[str],
    ) -> bool:
        """分类过滤 + 去重 + 可见性判定（顺序固定，便于审计复现）。"""
        if doc.id in seen:
            return False
        if category is not None and category not in doc.category:
            return False
        return self._visible(doc, role)

    def _visible(self, doc: KbDoc, role: str) -> bool:
        """最小权限判定：未定级仅 admin，dev 文档受开关控制。"""
        normalized = (role or "").strip().lower()
        is_admin = normalized == _ADMIN_ROLE
        if doc.is_restricted and not is_admin:
            return False
        if doc.ingest_mode == "dev" and not self._dev_mode:
            return False
        if not is_admin and doc.view_roles and "all" not in doc.view_roles:
            return normalized in doc.view_roles
        return True
