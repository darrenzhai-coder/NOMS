"""基线迁移：只建立 Alembic 版本记录，不创建任何业务表。

业务表必须对应已确认的 ``F-xxx``，在 M1 起逐个新增迁移（C-GEN-01、C-DATA-08）。
"""

from __future__ import annotations

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """基线：无 schema 变更。"""


def downgrade() -> None:
    """基线：无 schema 变更。"""
