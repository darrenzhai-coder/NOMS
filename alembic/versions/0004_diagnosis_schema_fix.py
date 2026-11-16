"""补齐 diagnosis 表缺失列（P0 阻断缺陷 G22 闭环后遗漏）。

此前 ``0003_operations_tables`` 仅按当时仓储 SQL 建表，但
``adapters/health_scorer.py:233`` 与 ``adapters/rul_predictor.py:289``
的 UPDATE 语句已引用 ``health_*`` 与 ``rul_*`` 列，生产库启动后写入会因
``no such column`` 失败。

本迁移补齐以下列：

- ``health_level``：健康等级（Text，对应 ``HealthLevel`` 枚举）
- ``health_trend``：退化趋势斜率（Float）
- ``health_direction``：趋势方向（Text，"improving"/"stable"/"declining"）
- ``health_confidence``：健康评分置信度（Float，[0, 1]）
- ``rul_hours``：剩余使用寿命点估计（Float，小时）
- ``rul_lower``：RUL 下限（Float，小时）
- ``rul_upper``：RUL 上限（Float，小时）
- ``rul_status``：RUL 状态（Text，对应 ``RulStatus`` 枚举）
- ``rul_confidence``：RUL 置信度（Float，[0, 1]）
- ``rul_method``：预测方法标识（Text，默认 "insufficient"）

现有行这些列留空（NULL），由仓储在下次写入时填充。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_diagnosis_schema_fix"
down_revision = "0003_operations_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """补齐 diagnosis 表缺失列。"""
    # 健康评分相关列
    op.add_column("diagnosis", sa.Column("health_level", sa.Text))
    op.add_column("diagnosis", sa.Column("health_trend", sa.Float))
    op.add_column("diagnosis", sa.Column("health_direction", sa.Text))
    op.add_column("diagnosis", sa.Column("health_confidence", sa.Float))

    # RUL 相关列
    op.add_column("diagnosis", sa.Column("rul_hours", sa.Float))
    op.add_column("diagnosis", sa.Column("rul_lower", sa.Float))
    op.add_column("diagnosis", sa.Column("rul_upper", sa.Float))
    op.add_column("diagnosis", sa.Column("rul_status", sa.Text))
    op.add_column("diagnosis", sa.Column("rul_confidence", sa.Float))
    op.add_column("diagnosis", sa.Column("rul_method", sa.Text))


def downgrade() -> None:
    """按依赖逆序删除补齐列。"""
    for col in (
        "rul_method",
        "rul_confidence",
        "rul_status",
        "rul_upper",
        "rul_lower",
        "rul_hours",
        "health_confidence",
        "health_direction",
        "health_trend",
        "health_level",
    ):
        op.drop_column("diagnosis", col)
