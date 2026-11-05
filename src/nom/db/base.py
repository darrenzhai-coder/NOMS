"""SQLAlchemy 声明式基类（M1 起承载领域表；M0 仅建立基线）。"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase

__all__ = ["Base"]


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""
