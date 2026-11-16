"""测试全局配置：保证仓库根目录可导入（``scripts.*``）。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


def pytest_addoption(parser):
    """添加命令行选项。"""
    parser.addoption(
        "--base-url",
        action="store",
        default="http://localhost:8000",
        help="Base URL for E2E tests",
    )


def pytest_configure(config):
    """配置 pytest。"""
    config.addinivalue_line("markers", "e2e: E2E end-to-end tests")


@pytest.fixture(scope="session")
def base_url(request):
    """返回测试基础 URL。"""
    return request.config.getoption("--base-url")
