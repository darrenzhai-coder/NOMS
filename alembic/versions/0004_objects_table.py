"""创建 objects 表（F-DATA-04 非结构化数据落盘）。

存储非结构化数据元信息：sha256 内容摘要、mime_type 媒体类型、
storage_path 相对路径、size_bytes 字节数、created_at 落盘时间。

本迁移按 config/data-classification.yaml 中 unstructured 分类的
字段定义建表；新增字段只改配置，不改 domain 代码（C-DOM-03/05/09）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_objects_table"
down_revision = "0003_operations_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建 objects 表。"""
    op.create_table(
        "objects",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("sha256", sa.Text, nullable=False),
        sa.Column("mime_type", sa.Text, nullable=False),
        sa.Column("storage_path", sa.Text, nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("created_at", sa.Text, nullable=False),
        sa.Column("updated_at", sa.Text, nullable=False),
        sa.UniqueConstraint("sha256", name="uq_objects_sha256"),
    )


def downgrade() -> None:
    """删除 objects 表。"""
    op.drop_table("objects")
