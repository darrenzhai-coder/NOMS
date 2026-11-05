"""只读探测的单元测试（C-ARCH-16）。"""

from __future__ import annotations

import socket
import sqlite3
from pathlib import Path

import pytest

from nom.adapters.probes import (
    check_db,
    check_disk_space,
    check_port,
    check_writable,
    find_free_port,
)

pytestmark = pytest.mark.unit


def test_missing_database_is_treated_as_pending_init(tmp_path: Path) -> None:
    result = check_db(tmp_path / "nom.db")
    assert result.ok is True
    assert "未初始化" in result.detail
    assert not (tmp_path / "nom.db").exists()


def test_existing_database_is_read_only_probed(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA user_version=7")
    connection.commit()
    connection.close()

    result = check_db(db_path)
    assert result.ok is True
    assert "user_version=7" in result.detail
    assert "无迁移记录" in result.detail


def test_disk_space_probe_passes_on_temp_dir(tmp_path: Path) -> None:
    assert check_disk_space(tmp_path).ok is True


def test_writable_probe_rejects_missing_dir(tmp_path: Path) -> None:
    result = check_writable(tmp_path / "missing")
    assert result.ok is False
    assert "不存在" in result.detail


def test_port_is_available_after_release() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    assert check_port("127.0.0.1", port).ok is True


def test_port_probe_detects_busy_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        result = check_port("127.0.0.1", port)
    assert result.ok is False
    assert "不可绑定" in result.detail


def test_db_newer_revision_is_rejected_not_reported_as_pending(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    connection.execute("INSERT INTO alembic_version VALUES ('9999_future')")
    connection.commit()
    connection.close()

    result = check_db(
        db_path,
        expected="0001_baseline",
        is_known=lambda revision: revision == "0001_baseline",
    )
    assert result.ok is False
    assert "高于当前程序" in result.detail


def test_find_free_port_skips_busy_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        busy = listener.getsockname()[1]
        if busy > 65534:
            pytest.skip("临时端口已到上限，无法验证漂移")
        candidate = find_free_port("127.0.0.1", busy, attempts=20)
    assert candidate is not None
    assert candidate != busy
