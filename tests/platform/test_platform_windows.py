"""WindowsPlatform 的单元测试（不依赖真实桌面会话）。"""

from __future__ import annotations

import os

import pytest

from nom.adapters.platform_windows import WindowsPlatform

pytestmark = pytest.mark.platform


def test_directories_follow_appdata(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    # C-DATA-15：Windows 数据目录为 %APPDATA%\NOM（Roaming），非 %LOCALAPPDATA%
    monkeypatch.setenv("APPDATA", str(tmp_path))
    platform = WindowsPlatform()
    assert platform.data_dir() == tmp_path / "NOM"
    assert platform.config_dir() == tmp_path / "NOM" / "config"
    assert platform.log_dir() == tmp_path / "NOM" / "logs"


def test_glibc_is_none_on_windows() -> None:
    assert WindowsPlatform().glibc_version() is None


def test_open_browser_returns_false_when_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise(_url: str) -> None:
        raise OSError("no handler")

    monkeypatch.setattr(os, "startfile", _raise, raising=False)
    assert WindowsPlatform().open_browser("http://127.0.0.1:8080") is False


def test_open_browser_returns_true_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def _record(url: str) -> None:
        calls.append(url)

    monkeypatch.setattr(os, "startfile", _record, raising=False)
    assert WindowsPlatform().open_browser("http://127.0.0.1:8080") is True
    assert calls == ["http://127.0.0.1:8080"]


def test_can_open_browser_requires_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SESSIONNAME", raising=False)
    assert WindowsPlatform().can_open_browser() is False
    monkeypatch.setenv("SESSIONNAME", "Console")
    monkeypatch.delenv("SSH_CONNECTION", raising=False)
    assert WindowsPlatform().can_open_browser() is True


def test_case_sensitivity_and_readonly_defaults() -> None:
    platform = WindowsPlatform()
    assert platform.is_case_sensitive_fs() is False
    assert platform.is_readonly_root() is False
    assert platform.os_tag() == "windows"
