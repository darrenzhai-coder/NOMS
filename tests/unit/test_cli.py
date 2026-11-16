"""CLI 参数与分派的测试。"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from nom import cli
from nom.application.config import PlatformConfig, Settings
from nom.application.self_check import CheckItem, summarize

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _clean_logging() -> None:
    yield
    logging.getLogger().handlers.clear()


def test_parser_accepts_all_documented_flags() -> None:
    args = cli.build_parser().parse_args(
        [
            "--host",
            "0.0.0.0",
            "--port",
            "8081",
            "--data-dir",
            "/var/lib/nom",
            "--config",
            "local.yaml",
            "--log-level",
            "DEBUG",
            "--no-browser",
            "--strict-port",
            "--check",
        ]
    )
    assert args.host == "0.0.0.0"
    assert args.port == 8081
    assert args.data_dir == Path("/var/lib/nom")
    assert args.config == Path("local.yaml")
    assert args.log_level == "DEBUG"
    assert args.no_browser is True
    assert args.strict_port is True
    assert args.check is True


def test_check_backup_restore_are_mutually_exclusive() -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["--check", "--backup"])


def _settings(tmp_path: Path) -> Settings:
    return Settings(platform=PlatformConfig(data_dir=tmp_path))


def test_check_returns_zero_when_all_pass(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda **_kwargs: _settings(tmp_path))
    monkeypatch.setattr(
        "nom.bootstrap.collect_checks",
        lambda _settings, **_kwargs: summarize([CheckItem("config", True, "ok")]),
    )
    assert cli.main(["--check"]) == cli.EXIT_OK


def test_check_returns_nonzero_on_failure(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda **_kwargs: _settings(tmp_path))
    monkeypatch.setattr(
        "nom.bootstrap.collect_checks",
        lambda _settings, **_kwargs: summarize([CheckItem("data_dir", False, "不可写")]),
    )
    assert cli.main(["--check"]) == cli.EXIT_FAILED


def test_backup_without_database_returns_failure(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda **_kwargs: _settings(tmp_path))
    assert cli.main(["--backup"]) == cli.EXIT_FAILED


def test_restore_missing_backup_returns_failure(tmp_path: Path, monkeypatch) -> None:
    """G07 已实现 restore：备份不存在时必须受控失败，而不是崩溃。"""
    monkeypatch.setattr(cli, "load_settings", lambda **_kwargs: _settings(tmp_path))
    assert cli.main(["--restore", "backups/2026-01-01"]) == cli.EXIT_FAILED


def test_config_error_returns_failure(monkeypatch) -> None:
    from nom.adapters.config_loader import ConfigError

    def _raise(**_kwargs):
        raise ConfigError("坏配置")

    monkeypatch.setattr(cli, "load_settings", _raise)
    assert cli.main([]) == cli.EXIT_FAILED
