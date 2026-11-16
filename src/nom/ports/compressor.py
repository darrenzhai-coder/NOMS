"""压缩端口（F-DATA-07、ADR-0012）。

业务代码通过本端口压缩字节数据，具体实现由适配器层注入。
禁止直接调用 ``pyarrow`` / ``snappy`` / ``gzip`` 等压缩库。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

__all__ = ["Compressor"]


@runtime_checkable
class Compressor(Protocol):
    """数据压缩器。

    压缩算法由具体实现决定；默认使用 Snappy（ADR-0012）。
    """

    def compress(self, data: bytes) -> bytes:
        """压缩字节数据。

        Args:
            data: 待压缩的原始字节。

        Returns:
            压缩后的字节。空输入返回空输出。

        Raises:
            ValueError: 输入非法（非 bytes）。
            RuntimeError: 压缩失败（如底层库异常）。
        """
        ...
