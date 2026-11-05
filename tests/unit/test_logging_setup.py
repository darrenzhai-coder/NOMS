"""结构化日志的单元测试（C-OBS-01/04/06）。"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from nom.adapters.logging_setup import JsonFormatter, RequestIdFilter, setup_logging
from nom.adapters.platform_fake import FakePlatform
from nom.application.config import LoggingConfig, PlatformConfig, Settings
from nom.application.context import request_id_var

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _restore_logging() -> None:
    yield
    logging.getLogger().handlers.clear()
    request_id_var.set("")


def _record(message: str = "hello") -> logging.LogRecord:
    return logging.LogRecord(
        name="nom.demo",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )


def test_json_formatter_includes_request_id() -> None:
    token = request_id_var.set("req-123")
    try:
        record = _record()
        assert RequestIdFilter().filter(record) is True
        payload = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert payload["request_id"] == "req-123"
    assert payload["level"] == "INFO"
    assert payload["message"] == "hello"
    assert payload["time"].endswith("Z")


def test_readonly_mode_does_not_create_log_dir(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    settings = Settings(
        platform=PlatformConfig(data_dir=tmp_path, log_dir=log_dir),
        logging=LoggingConfig(json=True, target="file"),
    )
    path = setup_logging(settings, FakePlatform(), to_file=False)
    assert path is None
    assert not log_dir.exists()


def test_file_mode_writes_utf8_json(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    settings = Settings(
        platform=PlatformConfig(data_dir=tmp_path, log_dir=log_dir),
        logging=LoggingConfig(json=True, target="file"),
    )
    path = setup_logging(settings, FakePlatform(), to_file=True)
    assert path is not None and path.exists()
    logging.getLogger("nom.demo").info("中文日志")
    text = path.read_text(encoding="utf-8")
    assert "中文日志" in text
    assert "request_id" in text
