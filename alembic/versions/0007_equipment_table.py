"""创建 equipment 表并补齐 lifecycle_json 列（F-DATA-06，GB/T 46129 6.2.3）。

背景：``0006_operations_data_model`` 曾对 ``equipment`` 执行 ``ADD COLUMN``，
但迁移链中没有任何迁移创建该表（``0001_baseline`` 只建版本记录），
导致空库升级到 head 时抛 ``no such table: equipment``，服务无法首启。

本迁移承接设备表的建表职责，并把 ``lifecycle_json`` 扩展一并纳管：

- 表不存在时按设备台账最简列结构创建；
- 列已存在时跳过 ``ADD COLUMN``，兼容既有手工建表的存量库。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_equipment_table"
down_revision = "0006_operations_data_model"
branch_labels = None
depends_on = None

_BASE_COLUMNS = (
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("system_id", sa.Text, nullable=False, server_default=""),
    sa.Column("code", sa.Text, nullable=False, server_default=""),
    sa.Column("name", sa.Text, nullable=False, server_default=""),
    sa.Column("created_at", sa.Text, nullable=False, server_default=""),
    sa.Column("updated_at", sa.Text, nullable=False, server_default=""),
)


def upgrade() -> None:
    """创建 equipment 表（若缺失）并补 lifecycle_json 列。"""
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "equipment" not in tables:
        op.create_table("equipment", *_BASE_COLUMNS)
        columns: set[str] = set()
    else:
        columns = {column["name"] for column in inspector.get_columns("equipment")}

    if "lifecycle_json" not in columns:
        op.add_column("equipment", sa.Column("lifecycle_json", sa.Text, nullable=True))


def downgrade() -> None:
    """删除 lifecycle_json 列；表若由本迁移创建则整表删除。"""
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "equipment" not in tables:
        return
    columns = {column["name"] for column in inspector.get_columns("equipment")}
    if "lifecycle_json" in columns:
        op.drop_column("equipment", "lifecycle_json")
    if {"id", "system_id", "code", "name", "created_at", "updated_at"} <= columns:
        op.drop_table("equipment")
