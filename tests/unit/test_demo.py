"""scripts/demo.py 的纯函数契约测试（A-06）。

不启动服务、不联网；只验证摘要压缩与演示 API 清单等纯逻辑。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT_PY = Path(__file__).resolve().parents[2] / "scripts" / "demo.py"


def _load_demo_module():
    spec = importlib.util.spec_from_file_location("nom_demo_script", SCRIPT_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo = _load_demo_module()


def test_summarize_short_body_unchanged() -> None:
    assert demo.summarize({"a": 1}) == '{"a": 1}'


def test_summarize_long_body_truncated() -> None:
    body = {"key": "x" * 300}
    result = demo.summarize(body, limit=50)
    assert len(result) == 50
    assert result.endswith("...")


def test_summarize_custom_limit() -> None:
    result = demo.summarize({"k": "x" * 100}, limit=30)
    assert len(result) == 30
    assert result.endswith("...")


def test_demo_apis_covers_core_business() -> None:
    assert "/api/dashboard/overview" in demo.DEMO_APIS
    assert "/api/equipment" in demo.DEMO_APIS
    assert "/api/warnings" in demo.DEMO_APIS


def test_demo_reuses_smoke_pages() -> None:
    """demo 必须复用 smoke_test 的页面清单，避免漂移。"""
    assert demo.smoke.PAGES[0] == "/login"
    assert "/dashboard" in demo.smoke.PAGES
    assert len(demo.smoke.PAGES) >= 10
