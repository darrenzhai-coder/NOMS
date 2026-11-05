"""LinuxPlatform 的替身分支测试（不访问真实 /proc 与网络）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom.adapters.platform_linux import LinuxPlatform

pytestmark = pytest.mark.platform

EXT4_MOUNTS = "\n".join(
    [
        "/dev/sda1 / ext4 rw,relatime 0 0",
        "srv:/export /data nfs4 rw,relatime 0 0",
        "/dev/sdb1 /mnt/usb vfat rw,relatime 0 0",
    ]
)


def _platform(text: str) -> LinuxPlatform:
    return LinuxPlatform(mounts_reader=lambda: text)


def test_network_fs_uses_longest_prefix() -> None:
    platform = _platform(EXT4_MOUNTS)
    assert platform.is_network_fs(Path("/data/sub/dir")) is True
    assert platform.is_network_fs(Path("/data")) is True
    assert platform.is_network_fs(Path("/var/lib")) is False


def test_root_is_case_sensitive_for_ext4() -> None:
    platform = _platform(EXT4_MOUNTS)
    assert platform.is_case_sensitive_fs() is True
    assert platform.is_case_sensitive_fs(Path("/mnt/usb")) is False


def test_readonly_root_detected() -> None:
    text = "/dev/sda1 / ext4 ro,relatime 0 0"
    platform = _platform(text)
    assert platform.is_readonly_root() is True


def test_readonly_root_false_when_mounts_unreadable() -> None:
    platform = _platform("")
    assert platform.is_readonly_root() is False


def test_missing_mounts_falls_back_to_safe_defaults() -> None:
    platform = _platform("")
    assert platform.is_network_fs(Path("/var")) is False
    assert platform.is_case_sensitive_fs() is True


def test_xdg_directories(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", "/tmp/xdg-data")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/tmp/xdg-config")
    monkeypatch.setenv("XDG_STATE_HOME", "/tmp/xdg-state")
    platform = _platform(EXT4_MOUNTS)
    assert platform.data_dir() == Path("/tmp/xdg-data/nom")
    assert platform.config_dir() == Path("/tmp/xdg-config/nom")
    assert platform.log_dir() == Path("/tmp/xdg-state/nom/logs")


def test_os_tag_and_glibc_shape() -> None:
    platform = _platform(EXT4_MOUNTS)
    assert platform.os_tag() == "linux"
    version = platform.glibc_version()
    # 在 Windows 上运行测试时返回 None；在 Linux 上应为三元组。
    assert version is None or (len(version) == 3 and all(isinstance(v, int) for v in version))
