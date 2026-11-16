"""Alembic 运行环境。

M0 只有基线迁移，``target_metadata`` 暂为 ``None``；
M1 起改为 ``from nom.db.base import Base`` 并传入 ``Base.metadata``。
连接串由 ``nom.db.schema.alembic_config`` 以编程方式注入。
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool

config = context.config
target_metadata = None


def _database_url() -> str:
    """读取数据库连接串，缺失时直接失败而不是回退到默认文件。"""
    url = config.get_main_option("sqlalchemy.url")
    if not url:
        raise RuntimeError("未设置 sqlalchemy.url，无法执行迁移")
    return url


def run_migrations_offline() -> None:
    """离线模式：只生成 SQL，不连接数据库。"""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """在线模式：连接数据库并执行迁移。"""
    connectable = create_engine(_database_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
