"""运维数据表（F-DATA-06，GB/T 46129 6.2.3）。

创建 4 张运维记录表。

注：``equipment`` 表的建表与 ``lifecycle_json`` 扩展由 ``0007_equipment_table``
负责——迁移链此前没有任何迁移创建 ``equipment``，在 0006 内 ``ADD COLUMN``
会在空库升级时报 ``no such table: equipment``。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_operations_data_model"
down_revision = "0005_merge_0004_heads"
branch_labels = None
depends_on = None

_TIMESTAMP_DEFAULTS = {"nullable": False, "server_default": sa.text("''")}


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.Text, **_TIMESTAMP_DEFAULTS),
        sa.Column("updated_at", sa.Text, **_TIMESTAMP_DEFAULTS),
    ]


def _operation_columns() -> list[sa.Column]:
    """四张运维表共用列结构。"""
    return [
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("equipment_id", sa.Text, nullable=False),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("recorded_at", sa.Text, nullable=False),
        sa.Column("operator_id", sa.Text, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("attachments", sa.Text),
        sa.Column("status", sa.Text, nullable=False, server_default="confirmed"),
        sa.Column("source", sa.Text, nullable=False, server_default="manual"),
        sa.Column("content_sha256", sa.Text),
        *_timestamps(),
    ]


def upgrade() -> None:
    """创建 4 张运维记录表。"""
    # 维修工单
    op.create_table(
        "maintenance_records",
        *_operation_columns(),
        sa.Index("ix_maintenance_eq_time", "equipment_id", "recorded_at"),
    )

    # 巡检记录
    op.create_table(
        "inspection_records",
        *_operation_columns(),
        sa.Index("ix_inspection_eq_time", "equipment_id", "recorded_at"),
    )

    # 备件台账
    op.create_table(
        "spare_parts",
        *_operation_columns(),
        sa.Index("ix_spare_eq_time", "equipment_id", "recorded_at"),
    )

    # 润滑记录
    op.create_table(
        "lubrication_records",
        *_operation_columns(),
        sa.Index("ix_lubrication_eq_time", "equipment_id", "recorded_at"),
    )


def downgrade() -> None:
    """逆序删除。"""
    for table in (
        "lubrication_records",
        "spare_parts",
        "inspection_records",
        "maintenance_records",
    ):
        op.drop_table(table)
