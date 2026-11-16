"""创建 audit_log 表与不可篡改触发器（F-SYS-09、ADR-0015）。

- 表为 append-only：``BEFORE DELETE`` / ``BEFORE UPDATE`` 均 ``RAISE(ABORT)``。
- 链字段 ``prev_hash`` / ``hash`` 由写入方在单写者事务内计算。
- 降级必须先删触发器再删表，否则无法清理。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_audit_log"
down_revision = "0007_equipment_table"
branch_labels = None
depends_on = None

_NO_DELETE = (
    "CREATE TRIGGER trg_audit_log_no_delete "
    "BEFORE DELETE ON audit_log BEGIN "
    "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
)

_NO_UPDATE = (
    "CREATE TRIGGER trg_audit_log_no_update "
    "BEFORE UPDATE ON audit_log BEGIN "
    "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
)


def upgrade() -> None:
    """创建审计表、索引与两个拒绝触发器。"""
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.Text, nullable=False),
        sa.Column("actor", sa.Text, nullable=False, server_default=""),
        sa.Column("role", sa.Text, nullable=False, server_default=""),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("target_type", sa.Text, nullable=False, server_default=""),
        sa.Column("target_id", sa.Text, nullable=False, server_default=""),
        sa.Column("result", sa.Text, nullable=False, server_default="success"),
        sa.Column("request_id", sa.Text, nullable=False, server_default=""),
        sa.Column("detail_json", sa.Text, nullable=False, server_default="{}"),
        sa.Column("prev_hash", sa.Text, nullable=False),
        sa.Column("hash", sa.Text, nullable=False),
        sa.Index("ix_audit_log_ts", "ts"),
        sa.Index("ix_audit_log_action", "action"),
        sqlite_autoincrement=True,
    )
    op.execute(_NO_DELETE)
    op.execute(_NO_UPDATE)


def downgrade() -> None:
    """先删触发器，再删表。"""
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_no_delete")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_no_update")
    op.drop_table("audit_log")
