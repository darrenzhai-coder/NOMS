"""数据保留清理端口（ADR-0018、GB/T 46129 7.4.2.7）。

应用层只依赖本协议；实际删除与占用统计由适配器实现。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from nom.domain.retention import DataTier

__all__ = ["RetentionRepository"]


@runtime_checkable
class RetentionRepository(Protocol):
    """分级数据清理与容量统计协议。"""

    def count_expired(self, tier: DataTier, cutoff_iso: str) -> int:
        """统计早于 cutoff 的可清理对象数量（审计数据恒为 0）。"""
        ...

    def purge_expired(self, tier: DataTier, cutoff_iso: str) -> int:
        """删除早于 cutoff 的对象并返回删除数量；审计数据不得删除。"""
        ...

    def usage_bytes(self) -> int:
        """返回数据目录当前实际占用字节数（只读统计）。"""
        ...
