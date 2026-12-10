"""Alembic 迁移的执行入口与版本查询（C-DATA-08：禁用 ``create_all``）。"""

from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from nom.db.engine import connect, connect_readonly

__all__ = [
    "ALEMBIC_DIR",
    "alembic_config",
    "current_revision",
    "expected_head",
    "expected_head_or_none",
    "is_known_revision",
    "upgrade_to_head",
]

_LOGGER = logging.getLogger("nom.db.schema")


def _resource_root() -> Path:
    """资源根目录：打包态为 PyInstaller 解包目录，开发态为仓库根。

    PyInstaller onedir 把 datas（``alembic/``、``templates/`` 等）放进
    ``_internal``，由 ``sys._MEIPASS`` 指向；此时不能再按源码相对路径推导，
    否则 ``--restore``/首启迁移会因找不到 ``alembic/`` 而无法启动（M4-01-BUG）。
    """
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parents[3]


ALEMBIC_DIR = _resource_root() / "alembic"


def alembic_config(db_path: Path | None = None) -> Config:
    """构造 Alembic 配置。

    直接以编程方式设置选项，不读取 ``alembic.ini``：Windows 中文环境的
    locale 可能是 GBK，而配置文件按 UTF-8 保存，读取会抛 ``UnicodeDecodeError``
    （C-CODE-12 要求显式 ``encoding="utf-8"``）。
    """
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    if db_path is not None:
        config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return config


def expected_head() -> str | None:
    """返回迁移脚本的 head 版本号；无脚本时返回 ``None``。"""
    script = ScriptDirectory.from_config(alembic_config())
    return script.get_current_head()


def expected_head_or_none() -> str | None:
    """读取迁移脚本 head；脚本缺失时返回 ``None`` 而不是让自检/启动崩溃。"""
    try:
        return expected_head()
    except Exception:  # noqa: BLE001 - 打包缺失脚本不应阻断启动
        _LOGGER.debug("无法读取迁移脚本 head", exc_info=True)
        return None


def current_revision(db_path: Path) -> str | None:
    """只读查询数据库当前的 Alembic 版本。"""
    if not db_path.exists():
        return None
    connection: sqlite3.Connection | None = None
    try:
        connection = connect_readonly(db_path)
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.Error:
        return None
    finally:
        if connection is not None:
            connection.close()
    return str(row[0]) if row else None


def is_known_revision(revision: str | None) -> bool:
    """判断版本号是否为当前迁移脚本已知版本（C-DATA-09）。

    ``None`` 表示数据库尚未初始化，视为可接受。未知版本按"高于程序"处理：
    启动流程必须拒绝运行并提示恢复备份，而不是尝试降级。
    """
    if revision is None:
        return True
    script = ScriptDirectory.from_config(alembic_config())
    try:
        script.get_revision(revision)
    except Exception:  # 未知版本会抛 ResolutionError
        return False
    return True


def upgrade_to_head(db_path: Path) -> None:
    """把数据库升级到最新迁移版本（正常启动流程调用，不在 ``--check`` 中调用）。

    首次创建时先用应用自身的连接建立 WAL 模式，确保迁移后的库文件保持 WAL。
    """
    if not db_path.exists():
        connection = connect(db_path)
        connection.close()
    command.upgrade(alembic_config(db_path), "head")
