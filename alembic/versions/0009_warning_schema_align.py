"""对齐 ``warning`` 表结构到 F-WARN-02 适配器（G15）。

背景：``0003_operations_tables`` 建的 ``warning`` 表使用旧列
（``fault_mode_code`` / ``level`` / ``value`` 等），而 ``SqliteWarningRepository``
使用 ``sensor_id`` / ``severity`` / ``message`` / ``acknowledged_*`` / ``feedback_*``。
列不一致会使预警确认/解决在已迁移环境返回 500。

本迁移把 ``warning`` 重建为**两者并集**的兼容 schema：
- 保留旧列（``fault_mode_code`` / ``level`` / ``value`` …），并给 NOT NULL 列加默认值，
  避免适配器写入时触发约束失败；
- 新增适配器列（``sensor_id`` / ``severity`` / ``message`` / ``acknowledged_*`` /
  ``feedback_*``）；
- 旧数据映射：``level`` → ``severity``，``handled_at``/``handled_by`` →
  ``acknowledged_at``/``acknowledged_by``，``handle_note`` → ``message``。

迁移可重复执行：若表已含适配器列则直接返回。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009_warning_schema_align"
down_revision = "0008_audit_log"
branch_labels = None
depends_on = None

_ALIGNED_COLUMNS = {"sensor_id", "severity", "message", "acknowledged_at", "feedback_at"}


def _columns() -> set[str]:
    """返回当前 ``warning`` 表列名集合（表不存在时为空）。"""
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("warning"):
        return set()
    return {column["name"] for column in inspector.get_columns("warning")}


def upgrade() -> None:
    """把 ``warning`` 重建为旧列 + 适配器列的兼容 schema。"""
    columns = _columns()
    if not columns:
        # 表不存在：交由适配器初始化建表。
        return
    if columns >= _ALIGNED_COLUMNS:
        # 已是兼容结构（适配器先于迁移建表，或迁移已执行）。
        return

    op.execute("ALTER TABLE warning RENAME TO warning_legacy")
    op.create_table(
        "warning",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("equipment_id", sa.Text, nullable=False),
        # 适配器列
        sa.Column("sensor_id", sa.Text, nullable=False, server_default=""),
        sa.Column("severity", sa.Text, nullable=False, server_default=""),
        sa.Column("message", sa.Text, nullable=False, server_default=""),
        sa.Column("acknowledged_at", sa.Text),
        sa.Column("acknowledged_by", sa.Text),
        sa.Column("feedback", sa.Text),
        sa.Column("feedback_at", sa.Text),
        sa.Column("feedback_by", sa.Text),
        # 旧列（保留以兼容既有读取方与测试）
        sa.Column("fault_mode_code", sa.Text, nullable=False, server_default=""),
        sa.Column("level", sa.Text, nullable=False, server_default=""),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="active"),
        sa.Column("rule_id", sa.Text),
        sa.Column("rule_version", sa.Text),
        sa.Column("value", sa.Float),
        sa.Column("threshold", sa.Float),
        sa.Column("first_seen_at", sa.Text),
        sa.Column("last_seen_at", sa.Text),
        sa.Column("handled_by", sa.Text),
        sa.Column("handled_at", sa.Text),
        sa.Column("handle_note", sa.Text),
        sa.Column("count", sa.Integer, server_default="1"),
        sa.Column("created_at", sa.Text, server_default=""),
        sa.Column("updated_at", sa.Text, server_default=""),
    )
    op.execute(
        """
        INSERT INTO warning (
            id, equipment_id, sensor_id, severity, message,
            acknowledged_at, acknowledged_by, feedback, feedback_at, feedback_by,
            fault_mode_code, level, type, status, rule_id, rule_version,
            value, threshold, first_seen_at, last_seen_at,
            handled_by, handled_at, handle_note, count, created_at, updated_at
        )
        SELECT
            id, equipment_id, '', level, COALESCE(handle_note, ''),
            handled_at, handled_by, NULL, NULL, NULL,
            fault_mode_code, level, type, status, rule_id, rule_version,
            value, threshold, first_seen_at, last_seen_at,
            handled_by, handled_at, handle_note, COALESCE(count, 1),
            COALESCE(created_at, ''), COALESCE(updated_at, '')
        FROM warning_legacy
        """
    )
    op.execute("DROP TABLE warning_legacy")
    op.create_index("idx_warning_equipment", "warning", ["equipment_id"])
    op.create_index("idx_warning_status", "warning", ["status"])
    op.create_index("idx_warning_severity", "warning", ["severity"])


def downgrade() -> None:
    """回退到 ``0003`` 的旧 ``warning`` 表结构。"""
    columns = _columns()
    if not columns or "fault_mode_code" not in columns or "severity" not in columns:
        return

    op.execute("ALTER TABLE warning RENAME TO warning_aligned")
    op.create_table(
        "warning",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("equipment_id", sa.Text, nullable=False),
        sa.Column("fault_mode_code", sa.Text, nullable=False, server_default=""),
        sa.Column("level", sa.Text, nullable=False),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("rule_id", sa.Text),
        sa.Column("rule_version", sa.Text),
        sa.Column("value", sa.Float),
        sa.Column("threshold", sa.Float),
        sa.Column("first_seen_at", sa.Text),
        sa.Column("last_seen_at", sa.Text),
        sa.Column("handled_by", sa.Text),
        sa.Column("handled_at", sa.Text),
        sa.Column("handle_note", sa.Text),
        sa.Column("count", sa.Integer, server_default="1"),
        sa.Column("created_at", sa.Text),
        sa.Column("updated_at", sa.Text),
    )
    op.execute(
        """
        INSERT INTO warning (
            id, equipment_id, fault_mode_code, level, type, status,
            rule_id, rule_version, value, threshold, first_seen_at, last_seen_at,
            handled_by, handled_at, handle_note, count, created_at, updated_at
        )
        SELECT
            id, equipment_id, COALESCE(fault_mode_code, ''), COALESCE(level, severity),
            type, status, rule_id, rule_version, value, threshold,
            first_seen_at, last_seen_at, handled_by, handled_at,
            COALESCE(handle_note, feedback, message), COALESCE(count, 1),
            created_at, updated_at
        FROM warning_aligned
        """
    )
    op.execute("DROP TABLE warning_aligned")
