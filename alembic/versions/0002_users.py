"""创建 users 表（F-SEC-01，C-DATA-08）。

存储用户凭证、角色、首登标志与锁定状态。口令以 PBKDF2-HMAC-SHA256
哈希存储，盐值单独存放；禁止明文口令落库（C-SEC-10）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_users"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建 users 表。"""
    op.create_table(
        "users",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("username", sa.Text, nullable=False, unique=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("password_salt", sa.Text, nullable=False),
        sa.Column("role", sa.Text, nullable=False, server_default="admin"),
        sa.Column("is_first_login", sa.Integer, nullable=False, server_default="1"),
        sa.Column("failed_attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("locked_until", sa.Text, nullable=True),
        sa.Column("created_at", sa.Text, nullable=False),
        sa.Column("updated_at", sa.Text, nullable=False),
    )


def downgrade() -> None:
    """删除 users 表。"""
    op.drop_table("users")
