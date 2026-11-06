"""随机数端口（C-ARCH-04）。

业务代码禁止直接调用 ``secrets``/``random``；随机字节必须经本端口注入，
以便测试使用确定性实现，保证审计可重放。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

__all__ = ["Rng"]


@runtime_checkable
class Rng(Protocol):
    """密码学安全随机数来源。"""

    def token_bytes(self, n: int) -> bytes:
        """返回 ``n`` 个密码学安全随机字节。"""
        ...

    def token_urlsafe(self, n: int) -> str:
        """返回 URL 安全的随机文本（基于 ``n`` 字节随机性）。"""
        ...
