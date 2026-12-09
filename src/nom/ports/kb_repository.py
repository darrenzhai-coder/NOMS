"""知识库检索端口（主文档 §6.3、AC-KB-01）。

只定义契约，不含 I/O：真实实现（SQLite FTS5）在 ``nom.adapters.kb_sqlite``。
检索结果为结构化数据类，禁止跨层传递裸 dict。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

__all__ = ["KbDoc", "KbHit", "KbRepository"]


@dataclass(frozen=True, slots=True)
class KbDoc:
    """一条知识库条目（文档级或切片级）。

    ``id`` 是条目主键（切片 ``chunk_id`` 或演示条目 ID）；``doc_id`` 用于
    合并去重与来源追溯。``classification`` 为空表示未定级，按受限处理。
    """

    id: str
    doc_id: str
    title: str
    section: str
    category: str
    text: str
    updated_at: str
    classification: str
    view_roles: tuple[str, ...]
    ingest_mode: str
    page: int | None = None
    status: str = ""

    @property
    def is_restricted(self) -> bool:
        """未定级（``classification`` 为空）一律按受限处理。"""
        return not self.classification.strip()


@dataclass(frozen=True, slots=True)
class KbHit:
    """检索命中：条目 + 命中片段（供前端展示，不参与判定）。"""

    doc: KbDoc
    snippet: str
    score: float = 0.0


@runtime_checkable
class KbRepository(Protocol):
    """知识库只读仓储端口。

    实现方必须保证：
    - 索引缺失、文件损坏或查询语法非法时返回空结果而不是抛错；
    - ``search`` 不做权限过滤（权限由 application 层统一裁决）；
    - ``rebuild_if_stale`` 只在服务路径调用，``--check`` 不得触发写盘。
    """

    def search(self, keyword: str, *, limit: int = 200) -> tuple[KbHit, ...]:
        """按关键词检索，返回命中条目（按索引顺序）。"""
        ...

    def list_entries(self, *, limit: int = 500) -> tuple[KbDoc, ...]:
        """返回文档级条目（按 ``doc_id`` 去重）。"""
        ...

    def rebuild_if_stale(self) -> bool:
        """当清单比索引新时重建索引，返回是否发生重建。"""
        ...
