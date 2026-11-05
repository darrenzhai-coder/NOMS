"""FakePlatform 替身行为测试（C-TEST-10 的 7 类分支）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom.adapters.platform_fake import FakePlatform
from nom.ports.platform import Platform

pytestmark = pytest.mark.platform


def test_fake_implements_protocol() -> None:
    assert isinstance(FakePlatform(), Platform)


def test_no_browser_branch() -> None:
    platform = FakePlatform.no_browser()
    assert platform.can_open_browser() is False
    assert platform.open_browser("http://127.0.0.1:8080") is False
    assert platform.browser_calls == ["http://127.0.0.1:8080"]


def test_case_insensitive_branch() -> None:
    assert FakePlatform.case_insensitive_fs().is_case_sensitive_fs() is False


def test_network_fs_branch() -> None:
    platform = FakePlatform.network_fs(Path("/mnt/share"))
    assert platform.is_network_fs(Path("/mnt/share")) is True
    assert platform.is_network_fs(Path("/var")) is False


def test_old_glibc_branch() -> None:
    assert FakePlatform.old_glibc().glibc_version() == (2, 17, 0)


def test_readonly_root_branch() -> None:
    assert FakePlatform.readonly_root().is_readonly_root() is True


def test_non_utf8_locale_branch() -> None:
    assert FakePlatform.non_utf8_locale().locale_is_utf8() is False


def test_readonly_dir_branch() -> None:
    platform = FakePlatform.readonly_dir()
    assert platform.data_dir() == Path("/fake/readonly")


def test_open_browser_never_launches_real_browser() -> None:
    platform = FakePlatform()
    assert platform.open_browser("http://127.0.0.1:8080") is True
    platform.open_browser("http://127.0.0.1:8080/health")
    assert platform.browser_calls == [
        "http://127.0.0.1:8080",
        "http://127.0.0.1:8080/health",
    ]
