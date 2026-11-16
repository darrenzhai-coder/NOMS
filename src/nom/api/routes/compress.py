"""GET /api/compress/stats：压缩统计（F-DATA-07、ADR-0012）。

可选功能：未装配压缩器时返回 501。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode

__all__ = ["create_compress_router", "inject_compressor"]

_LOGGER = logging.getLogger("nom.api.compress")


@dataclass(frozen=True, slots=True)
class CompressStats:
    """压缩统计摘要。"""

    compressor: str
    total_calls: int
    avg_ratio: float
    last_ratio: float


# 运行时注入的压缩器实例（必须实现 get_stats() -> dict[str, Any]）
_compressor: object | None = None


def _get_stats() -> CompressStats:
    """获取压缩统计；未装配时抛 501。"""
    if _compressor is None:
        raise RuntimeError("压缩器未装配")
    raw = getattr(_compressor, "get_stats", lambda: {})()
    return CompressStats(
        compressor=raw.get("compressor", "unknown"),
        total_calls=raw.get("total_calls", 0),
        avg_ratio=raw.get("avg_ratio", 1.0),
        last_ratio=raw.get("last_ratio", 1.0),
    )


def create_compress_router() -> APIRouter:
    """创建压缩统计路由。"""
    router = APIRouter(tags=["压缩"])

    @router.get(
        "/api/compress/stats",
        response_model=Envelope,
        summary="获取压缩统计",
        description="返回当前压缩器的调用次数、平均压缩比、最近压缩比。",
    )
    async def compress_stats() -> Envelope:
        """返回压缩器运行统计。"""
        try:
            stats = _get_stats()
        except RuntimeError:
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message="压缩器未装配",
            )
        return Envelope.success(
            {
                "compressor": stats.compressor,
                "total_calls": stats.total_calls,
                "avg_ratio": stats.avg_ratio,
                "last_ratio": stats.last_ratio,
            }
        )

    return router


def inject_compressor(compressor: object) -> None:
    """注入压缩器实例（由 bootstrap 调用）。"""
    global _compressor
    _compressor = compressor
    _LOGGER.info("压缩器已装配：%s", type(compressor).__name__)
