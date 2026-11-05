"""装配根启动守卫的单元测试（C-ARCH-20、C-DATA-16、ADR-0001）。"""

from __future__ import annotations

import socket
import sqlite3
from pathlib import Path

import pytest

from nom.adapters.platform_fake import FakePlatform
from nom.application.config import DataConfig, PlatformConfig, Settings
from nom.bootstrap import (
    EXIT_FAILED,
    guard_filesystem,
    resolve_listen_port,
    run_backup,
)

pytestmark = pytest.mark.unit


def test_guard_filesystem_rejects_network_fs(tmp_path: Path) -> None:
    settings = Settings(platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=True))
    platform = FakePlatform.network_fs(tmp_path)
    error = guard_filesystem(settings, platform)
    assert error is not None
    assert "网络文件系统" in error


def test_guard_filesystem_allows_when_disabled(tmp_path: Path) -> None:
    settings = Settings(platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False))
    platform = FakePlatform.network_fs(tmp_path)
    assert guard_filesystem(settings, platform) is None


def test_guard_filesystem_allows_local_disk(tmp_path: Path) -> None:
    settings = Settings(platform=PlatformConfig(data_dir=tmp_path))
    assert guard_filesystem(settings, FakePlatform()) is None


def test_strict_port_refuses_busy_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        busy = listener.getsockname()[1]
        port, note = resolve_listen_port("127.0.0.1", busy, strict=True)
    assert port is None
    assert note is not None and "严格端口" in note


def test_desktop_port_drifts_when_not_strict() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        busy = listener.getsockname()[1]
        if busy > 65534:
            pytest.skip("临时端口已到上限，无法验证漂移")
        port, note = resolve_listen_port("127.0.0.1", busy, strict=False)
    assert port is not None
    assert port != busy
    assert note is not None and "漂移" in note


def test_free_port_is_used_as_is() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    port, note = resolve_listen_port("127.0.0.1", free, strict=True)
    assert port == free
    assert note is None


def test_run_backup_returns_failure_when_target_is_unusable(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE t (x INTEGER)")
    connection.commit()
    connection.close()

    blocked = tmp_path / "backups"
    blocked.write_text("不是目录", encoding="utf-8")
    settings = Settings(data=DataConfig(db_path=db_path, backup_dir=blocked, backup_keep=7))

    assert run_backup(settings) == EXIT_FAILED
