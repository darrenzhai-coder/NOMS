"""服务注册表与子命令分派（D-02、ADR-0006）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom import cli
from nom.application.config import AppConfig, DataConfig, PlatformConfig, Settings
from nom.services import cli as service_cli
from nom.services.registry import (
    SERVICE_NAMES,
    get_spec,
    internal_base_url,
    is_loopback_host,
    resolve_port,
)
from nom.services.runner import (
    ServiceStartupError,
    _apply_service_overrides,
    resolve_service_paths,
)

pytestmark = pytest.mark.unit


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        app=AppConfig(),
        data=DataConfig(db_path=Path("db/nom.db"), ts_dir=Path("ts")),
        platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False),
    )


def test_service_names_match_registry() -> None:
    assert SERVICE_NAMES == ("api", "writer", "rules", "model", "report")


def test_get_spec_rejects_unknown_name() -> None:
    with pytest.raises(ValueError):
        get_spec("unknown")


def test_resolve_port_env_override(monkeypatch) -> None:
    monkeypatch.setenv("NOM_SERVICE_RULES_PORT", "18091")
    assert resolve_port("rules") == 18091
    assert resolve_port("rules", 19091) == 19091
    monkeypatch.setenv("NOM_SERVICE_RULES_PORT", "not-a-port")
    assert resolve_port("rules") == 8091


def test_internal_base_url_is_loopback() -> None:
    assert internal_base_url("writer") == "http://127.0.0.1:8090"
    assert is_loopback_host("::1") is True
    assert is_loopback_host("0.0.0.0") is False


def test_service_mode_rejects_non_loopback_for_internal_services(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with pytest.raises(ServiceStartupError):
        _apply_service_overrides(settings, spec=get_spec("rules"), host="0.0.0.0", port=None)
    effective = _apply_service_overrides(settings, spec=get_spec("api"), host="0.0.0.0", port=18080)
    assert effective.app.listen_host == "0.0.0.0"
    assert effective.app.listen_port == 18080
    assert effective.app.strict_port is True


def test_service_mode_forces_strict_port(tmp_path: Path) -> None:
    effective = _apply_service_overrides(
        _settings(tmp_path), spec=get_spec("writer"), host=None, port=None
    )
    assert effective.app.strict_port is True
    assert effective.app.listen_host == "127.0.0.1"
    assert effective.app.listen_port == 8090


def test_resolve_service_paths_uses_data_dir(tmp_path: Path) -> None:
    db_path, ts_dir = resolve_service_paths(_settings(tmp_path), tmp_path)
    assert db_path == tmp_path / "db" / "nom.db"
    assert ts_dir == tmp_path / "ts"


def test_service_cli_requires_name() -> None:
    with pytest.raises(SystemExit):
        service_cli.service_main(["--check"])


def test_service_cli_list_returns_ok(capsys) -> None:
    assert service_cli.service_main(["--list"]) == service_cli.EXIT_OK
    out = capsys.readouterr().out
    for name in SERVICE_NAMES:
        assert name in out


def test_nom_cli_dispatches_service_subcommand(monkeypatch) -> None:
    calls: list[list[str]] = []

    def _fake_service_main(argv):
        calls.append(list(argv))
        return 7

    monkeypatch.setattr("nom.services.cli.service_main", _fake_service_main)
    assert cli.main(["service", "--name", "writer"]) == 7
    assert calls == [["--name", "writer"]]


def test_nom_cli_without_service_unchanged(monkeypatch) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda **_kwargs: None)
    assert cli.main([]) == cli.EXIT_FAILED
