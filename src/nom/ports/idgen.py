"""标识生成端口（C-ARCH-04）。

业务代码禁止直接调用 ``uuid.uuid4()``；所有唯一标识必须经本端口注入，
以便测试使用确定性实现。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

__all__ = ["IdGen"]


@runtime_checkable
class IdGen(Protocol):
    """唯一标识生成器。"""

    def new_id(self) -> str:
        """返回一个新的、全局唯一且仅含 ASCII 安全字符的标识。"""
        ...
