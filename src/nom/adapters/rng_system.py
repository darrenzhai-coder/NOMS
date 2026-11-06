"""``Rng`` 的系统实现：基于标准库 ``secrets``（C-ARCH-04）。

外部不确定性只允许出现在适配器；业务代码经端口注入。
"""

from __future__ import annotations

import secrets

__all__ = ["SystemRng"]


class SystemRng:
    """基于 ``secrets`` 的密码学安全随机数生成器。"""

    def token_bytes(self, n: int) -> bytes:
        """返回 ``n`` 个密码学安全随机字节。"""
        return secrets.token_bytes(n)

    def token_urlsafe(self, n: int) -> str:
        """返回 URL 安全的随机文本。"""
        return secrets.token_urlsafe(n)
