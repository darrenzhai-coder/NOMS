"""合并 0004 双头：diagnosis_schema_fix + objects_table。

此前 ``0004_diagnosis_schema_fix`` 与 ``0004_objects_table`` 因并行开发
产生双头，alembic 升级 ``head`` 时报 ``Multiple head revisions``。

本迁移为纯合并，无 DDL 变更。
"""

from __future__ import annotations

revision = "0005_merge_0004_heads"
down_revision = ("0004_diagnosis_schema_fix", "0004_objects_table")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """纯合并，无 DDL。"""
    pass


def downgrade() -> None:
    """纯合并，无 DDL。"""
    pass
