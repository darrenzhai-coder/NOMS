"""会话签名密钥解析单测（C-SEC-11、Q-01）。"""

from __future__ import annotations

from pathlib import Path

from nom.application.config import AppConfig, PlatformConfig, Settings
from nom.application.session_secret import SESSION_SECRET_FILENAME, resolve_session_secret


def _settings(tmp_path: Path | None = None, probe_token: str | None = None) -> Settings:
    return Settings(
        app=AppConfig(probe_token=probe_token),
        platform=PlatformConfig(data_dir=tmp_path),
    )


def test_probe_token_has_priority(tmp_path: Path) -> None:
    settings = _settings(tmp_path, "probe-secret")
    assert resolve_session_secret(settings) == "probe-secret"


def test_generates_and_persists_random_secret(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    first = resolve_session_secret(settings)
    assert len(first) == 64

    path = tmp_path / SESSION_SECRET_FILENAME
    assert path.is_file()
    assert path.read_text(encoding="utf-8") == first
    assert resolve_session_secret(_settings(tmp_path)) == first


def test_without_data_dir_uses_process_secret() -> None:
    assert resolve_session_secret(_settings(None)) == resolve_session_secret(_settings(None))
