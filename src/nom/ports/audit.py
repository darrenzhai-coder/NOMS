"""审计仓储端口（C-ARCH-02）。

``AuditWriter`` 只暴露追加与读取能力，不暴露 UPDATE/DELETE；
链字段由适配器在写事务内补齐（ADR-0015）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from nom.domain.audit import AuditEntry, AuditRecord

__all__ = ["AuditFilter", "AuditQueryReader", "AuditReader", "AuditWriter"]


@dataclass(frozen=True, slots=True)
class AuditFilter:
    """审计查询过滤条件（全部可选，时间为 ISO8601 文本）。"""

    start_ts: str | None = None
    end_ts: str | None = None
    actor: str | None = None
    action: str | None = None
    result: str | None = None


@runtime_checkable
class AuditWriter(Protocol):
    """审计追加端口。"""

    def append(self, record: AuditRecord) -> int:
        """追加一条记录并返回自增 id；队列满或写失败由实现抛出 ``AppError``。"""
        ...


@runtime_checkable
class AuditReader(Protocol):
    """审计读取与链校验端口。"""

    def list_entries(self, limit: int = 1000) -> Sequence[AuditEntry]: ...

    def verify_chain(self) -> bool: ...


@runtime_checkable
class AuditQueryReader(AuditReader, Protocol):
    """分页查询端口（G06、GB/T 46129 7.1.3/7.5.6）。"""

    def query(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        filters: AuditFilter | None = None,
    ) -> tuple[Sequence[AuditEntry], int]:
        """返回 ``(当前页记录, 命中总数)``；按 id 倒序。"""
        ...

    def get_entry(self, entry_id: int) -> AuditEntry | None: ...
