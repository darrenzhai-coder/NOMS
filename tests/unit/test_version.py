"""版本号单一来源的测试（C-DOC-03 可追溯性）。"""

from __future__ import annotations

import pytest

from nom import __version__
from nom.application.config import AppConfig
from nom.cli import build_parser

pytestmark = pytest.mark.unit


def test_app_config_uses_package_version() -> None:
    assert AppConfig().version == __version__


def test_cli_version_uses_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--version"])
    assert capsys.readouterr().out.strip() == f"nom {__version__}"
