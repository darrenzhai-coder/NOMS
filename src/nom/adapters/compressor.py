"""压缩器适配器（F-DATA-07、ADR-0012）。

- ``SnappyCompressor``：基于 pyarrow 的 Snappy 压缩（默认，生产用）。
- ``NoopCompressor``：恒等映射（测试用，避免引入 pyarrow 依赖）。
"""

from __future__ import annotations

import logging
from typing import Any

__all__ = ["SnappyCompressor", "NoopCompressor"]

_LOGGER = logging.getLogger("nom.adapters.compressor")


class SnappyCompressor:
    """Snappy 压缩器（pyarrow 实现）。

    特性：
    - 压缩比约 2–5x（视数据类型）
    - 单批次压缩延迟 &lt;5ms
    - 无外部依赖（pyarrow 已在 requirements.lock 中）
    """

    __slots__ = ("_compress_ratio_sum", "_compress_count", "_last_ratio")

    def __init__(self) -> None:
        self._compress_ratio_sum = 0.0
        self._compress_count = 0
        self._last_ratio = 0.0

    def compress(self, data: bytes) -> bytes:
        """使用 Snappy 压缩字节数据。

        Args:
            data: 待压缩的原始字节。

        Returns:
            压缩后的字节。空输入返回空输出。

        Raises:
            ValueError: 输入非 bytes。
            RuntimeError: pyarrow 压缩失败。
        """
        if not isinstance(data, bytes):
            raise ValueError(
                f"SnappyCompressor.compress 输入必须是 bytes，实际为 {type(data).__name__}"
            )

        if not data:
            return b""

        try:
            import pyarrow as pa
        except ImportError as exc:
            raise RuntimeError("pyarrow 未安装，无法使用 Snappy 压缩") from exc

        try:
            compressed = pa.compress(data, codec="snappy")
            result = compressed.as_py() if hasattr(compressed, "as_py") else compressed.to_pybytes()
        except Exception as exc:
            _LOGGER.error("Snappy 压缩失败：%s", exc, exc_info=True)
            raise RuntimeError(f"Snappy 压缩失败：{exc}") from exc

        # 更新压缩比统计
        original_size = len(data)
        compressed_size = len(result)
        ratio = original_size / compressed_size if compressed_size > 0 else 0.0
        self._compress_ratio_sum += ratio
        self._compress_count += 1
        self._last_ratio = ratio

        _LOGGER.debug(
            "Snappy 压缩：%d → %d 字节（%.2fx）",
            original_size,
            compressed_size,
            ratio,
        )

        return result

    def get_stats(self) -> dict[str, Any]:
        """返回压缩统计信息（兼容 CompressStatsProvider）。"""
        return self.stats()

    def stats(self) -> dict[str, Any]:
        """返回压缩统计信息。"""
        avg_ratio = (
            self._compress_ratio_sum / self._compress_count if self._compress_count > 0 else 0.0
        )
        return {
            "compressor": "snappy",
            "total_calls": self._compress_count,
            "avg_ratio": round(avg_ratio, 3),
            "last_ratio": round(self._last_ratio, 3),
        }


class NoopCompressor:
    """恒等压缩器（测试用）。

    不执行任何压缩，直接返回输入字节。
    用于测试环境避免引入 pyarrow 依赖。
    """

    __slots__ = ()

    def compress(self, data: bytes) -> bytes:
        """恒等映射：返回输入字节本身。

        Args:
            data: 输入字节。

        Returns:
            与输入完全相同的字节。

        Raises:
            ValueError: 输入非 bytes。
        """
        if not isinstance(data, bytes):
            raise ValueError(
                f"NoopCompressor.compress 输入必须是 bytes，实际为 {type(data).__name__}"
            )
        return data

    def get_stats(self) -> dict[str, Any]:
        """返回压缩统计信息（兼容 CompressStatsProvider）。"""
        return self.stats()

    def stats(self) -> dict[str, Any]:
        """返回压缩统计信息。"""
        return {
            "compressor": "noop",
            "total_calls": 0,
            "avg_ratio": 1.0,
            "last_ratio": 1.0,
        }
