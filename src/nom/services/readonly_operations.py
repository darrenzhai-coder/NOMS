"""只读运维仓储代理（D-03、ADR-0006 §2）。

多服务模式下 ``nom-api`` 只查询运维数据；写方法显式返回 503，
不得回退到本地写。运维写转发的操作白名单与 writer 处理器
登记为后续 D-03 剩余项（见 ``docs/risk-register.md`` T-30）。
"""

from __future__ import annotations

from pathlib import Path

from nom.adapters.operations_sqlite import SqliteOperationsRepository
from nom.application.errors import AppError, ErrorCode

__all__ = ["ReadonlyOperationsRepository"]

_MESSAGE = "运维写入在多服务模式下尚未转发到 nom-writer（D-03 剩余项）"


class ReadonlyOperationsRepository:
    """查询走 ``mode=ro``，写方法一律 503。"""

    __slots__ = ("_inner",)

    def __init__(self, db_path: Path) -> None:
        self._inner = SqliteOperationsRepository(db_path, readonly=True)

    def __getattr__(self, name: str) -> object:
        if name.startswith("save_"):
            raise AppError(ErrorCode.UNAVAILABLE, _MESSAGE)
        return getattr(self._inner, name)
