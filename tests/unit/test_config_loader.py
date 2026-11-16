"""配置加载的单元测试（优先级、占位符展开、错误处理）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom.adapters.config_loader import ConfigError, load_settings
from nom.adapters.platform_fake import FakePlatform

pytestmark = pytest.mark.unit

MINIMAL_YAML = """
app:
  name: NOM
  version: 1.2.0
  listen_host: 127.0.0.1
  listen_port: 8080
  strict_port: false
  open_browser: auto
  trust_forwarded_headers: false
platform:
  data_dir: null
  config_dir: null
  log_dir: null
  forbid_network_fs: true
data:
  db_path: "${DATA_DIR}/db/nom.db"
  ts_dir: "${DATA_DIR}/ts"
  retention_days: 540
  backup_dir: "${DATA_DIR}/db/backups"
  backup_keep: 7
  quality_gate:
    range_check: true
    jump_rate_limit: 0.25
    flatline_points: 10
diagnosis:
  confidence:
    high: 0.75
    low: 0.45
  min_valid_sensors: 4
  health_weights:
    anomaly: 30
    fault_prob: 25
    life_consumed: 25
    rul_low: 20
rules:
  dir: config/rules
  default_cooldown: 30m
  default_sustain_points: 3
analysis:
  target_efficiency: 0.92
  annual_hours: 8760
  electricity_price: 0.65
  carbon_factor: 0.785
logging:
  level: INFO
  json: true
  file_rotate:
    max_bytes: 52428800
    backup_count: 14
  target: file
auth:
  enabled: true
  session_timeout_minutes: 60
  cookie_name: nom_session
  cookie_secure: auto
  csrf_enabled: true
  max_failed_attempts: 5
  lockout_minutes: 15
  bootstrap_admin: random
concurrency:
  write_queue_max: 1000
  write_queue_timeout_ms: 2000
  diagnosis_parallel: 2
"""


def _write_config(tmp_path: Path, text: str = MINIMAL_YAML) -> Path:
    path = tmp_path / "default.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_and_placeholder_expansion(tmp_path: Path) -> None:
    config = _write_config(tmp_path)
    settings = load_settings(FakePlatform(), config_path=config)
    assert settings.app.listen_port == 8080
    assert settings.platform.data_dir == Path("/fake/nom/data").resolve()
    assert settings.data.db_path == (Path("/fake/nom/data").resolve() / "db/nom.db")
    assert settings.diagnosis.health_weights == (30, 25, 25, 20)


def test_cli_overrides_win_over_yaml(tmp_path: Path) -> None:
    config = _write_config(tmp_path)
    settings = load_settings(
        FakePlatform(),
        config_path=config,
        cli_overrides={
            "listen_host": "0.0.0.0",
            "listen_port": 9090,
            "data_dir": tmp_path / "data",
            "log_level": "debug",
            "open_browser": "never",
        },
    )
    assert settings.app.listen_host == "0.0.0.0"
    assert settings.app.listen_port == 9090
    assert settings.platform.data_dir == (tmp_path / "data").resolve()
    assert settings.logging.level == "DEBUG"
    assert settings.app.open_browser == "never"


def test_env_overrides_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = _write_config(tmp_path)
    monkeypatch.setenv("NOM_PORT", "7070")
    monkeypatch.setenv("NOM_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("NOM_NO_BROWSER", "1")
    settings = load_settings(FakePlatform(), config_path=config)
    assert settings.app.listen_port == 7070
    assert settings.logging.level == "WARNING"
    assert settings.app.open_browser == "never"


def test_local_yaml_overrides_default(tmp_path: Path) -> None:
    config = _write_config(tmp_path)
    (tmp_path / "local.yaml").write_text("app:\n  listen_port: 6060\n", encoding="utf-8")
    settings = load_settings(FakePlatform(), config_path=config)
    assert settings.app.listen_port == 6060


def test_unknown_section_is_rejected(tmp_path: Path) -> None:
    config = _write_config(tmp_path, MINIMAL_YAML + "\nunknown_section:\n  a: 1\n")
    with pytest.raises(ConfigError, match="未知配置段"):
        load_settings(FakePlatform(), config_path=config)


def test_type_error_is_reported(tmp_path: Path) -> None:
    config = _write_config(tmp_path, "app:\n  listen_port: not-a-number\n")
    with pytest.raises(ConfigError, match="listen_port"):
        load_settings(FakePlatform(), config_path=config)


def test_invalid_range_is_rejected(tmp_path: Path) -> None:
    config = _write_config(tmp_path, MINIMAL_YAML.replace("listen_port: 8080", "listen_port: 0"))
    with pytest.raises(ConfigError, match="app.listen_port"):
        load_settings(FakePlatform(), config_path=config)


def test_missing_config_file_reports_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="无法读取配置文件"):
        load_settings(FakePlatform(), config_path=tmp_path / "missing.yaml")
