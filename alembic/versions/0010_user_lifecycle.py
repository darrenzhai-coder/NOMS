"""用户生命周期与会话失效字段（F-SYS-08、AC-SYS-06，G04）。

新增列（均带默认值，存量库可直接升级）：

- ``disabled``：禁用标志（1 = 禁用）；
- ``session_version``：会话版本号，改密/改角色/禁用/启用/软删时递增；
- ``deleted_at``：软删除时间（非空表示已删除）；
- ``created_by``：创建人用户名（审计追溯辅助字段）。

空库与存量库均可升级；``users`` 表不存在时跳过（由 0002 负责建表）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010_user_lifecycle"
down_revision = "0009_warning_schema_align"
branch_labels = None
depends_on = None

_COLUMNS = (
    ("disabled", sa.Integer, "0"),
    ("session_version", sa.Integer, "0"),
    ("deleted_at", sa.Text, None),
    ("created_by", sa.Text, ""),
)


def _columns() -> set[str]:
    """返回当前 ``users`` 表列名集合（表不存在时为空）。"""
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("users"):
        return set()
    return {column["name"] for column in inspector.get_columns("users")}


def upgrade() -> None:
    """逐列新增；已存在则跳过（可重复执行）。"""
    existing = _columns()
    if not existing:
        return
    for name, column_type, default in _COLUMNS:
        if name in existing:
            continue
        kwargs: dict[str, object] = {"nullable": True}
        if default is not None:
            kwargs["nullable"] = False
            kwargs["server_default"] = default
        op.add_column("users", sa.Column(name, column_type, **kwargs))


def downgrade() -> None:
    """SQLite 3.35+ 支持 DROP COLUMN；逐列回退。"""
    existing = _columns()
    for name, _column_type, _default in reversed(_COLUMNS):
        if name not in existing:
            continue
        with op.batch_alter_table("users") as batch:
            batch.drop_column(name)
