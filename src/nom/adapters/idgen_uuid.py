"""``IdGen`` 的 UUID4 实现（外部不确定性只允许出现在适配器，C-ARCH-04）。"""

from __future__ import annotations

import uuid

__all__ = ["UuidIdGen"]


class UuidIdGen:
    """基于 ``uuid4`` 的标识生成器，输出 32 位十六进制字符串。"""

    def new_id(self) -> str:
        """返回去掉连字符的 UUID4 文本（仅 ASCII 十六进制）。"""
        return uuid.uuid4().hex
