"""创建运维业务表并补齐时间戳（G22、C-DATA-08）。

此前 ``diagnosis``/``feature_set``/``warning``/``data_quality``/``report``
仅存在于测试内建表，生产库启动后写入会因 ``no such table`` 失败。
本迁移按现有仓储 SQL 的列建表，并补 ``created_at``/``updated_at``
（``docs/data-dictionary.md`` §2）。

``created_at``/``updated_at`` 保留空串 server_default 仅作兼容兜底：
仓储必须用注入的 ``Clock`` 显式写入，空串视为历史行。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_operations_tables"
down_revision = "0002_users"
branch_labels = None
depends_on = None

_TIMESTAMP_DEFAULTS = {"nullable": False, "server_default": sa.text("''")}


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.Text, **_TIMESTAMP_DEFAULTS),
        sa.Column("updated_at", sa.Text, **_TIMESTAMP_DEFAULTS),
    ]


def upgrade() -> None:
    """创建五张业务表。"""
    op.create_table(
        "diagnosis",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("equipment_id", sa.Text, nullable=False),
        sa.Column("observed_at", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("anomaly_score", sa.Float),
        sa.Column("fault_mode_code", sa.Text),
        sa.Column("fault_probs", sa.Text),
        sa.Column("health_score", sa.Float),
        sa.Column("evidence", sa.Text),
        sa.Column("rule_hits", sa.Text),
        sa.Column("model_version", sa.Text),
        sa.Column("feature_version", sa.Text),
        sa.Column("rule_version", sa.Text),
        sa.Column("data_source", sa.Text),
        sa.Column("confidence", sa.Float),
        *_timestamps(),
        sa.UniqueConstraint("equipment_id", "observed_at", name="uq_diagnosis_eq_obs"),
    )

    op.create_table(
        "feature_set",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("equipment_id", sa.Text, nullable=False),
        sa.Column("observed_at", sa.Text, nullable=False),
        sa.Column("feature_version", sa.Text, nullable=False),
        sa.Column("payload", sa.Text),
        sa.Column("sha256", sa.Text),
        *_timestamps(),
        sa.UniqueConstraint("equipment_id", "observed_at", name="uq_feature_eq_obs"),
    )

    op.create_table(
        "warning",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("equipment_id", sa.Text, nullable=False),
        sa.Column("fault_mode_code", sa.Text, nullable=False),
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
        *_timestamps(),
    )

    op.create_table(
        "data_quality",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("equipment_id", sa.Text, nullable=False),
        sa.Column("sensor_id", sa.Text, nullable=False),
        sa.Column("observed_at", sa.Text, nullable=False),
        sa.Column("grade", sa.Text, nullable=False),
        sa.Column("reasons", sa.Text),
        *_timestamps(),
        sa.UniqueConstraint(
            "equipment_id", "sensor_id", "observed_at", name="uq_quality_eq_sensor_obs"
        ),
    )

    op.create_table(
        "report",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("period_start", sa.Text, nullable=False),
        sa.Column("period_end", sa.Text, nullable=False),
        sa.Column("content", sa.Text),
        sa.Column("model_version", sa.Text),
        sa.Column("generated_by", sa.Text),
        sa.Column("generated_at", sa.Text),
        sa.Column("data_source", sa.Text),
        *_timestamps(),
    )


def downgrade() -> None:
    """按依赖逆序删除五张业务表。"""
    for table in ("report", "data_quality", "warning", "feature_set", "diagnosis"):
        op.drop_table(table)
