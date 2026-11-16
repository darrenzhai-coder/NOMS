"""导航校验脚本测试（G18 / GB/T 46129—2025 7.5.1）。

覆盖：
1. 真实仓库齐全 → 退出码 0；
2. 故意缺模板 / 导航缺项 / 后端缺路由 / 残留已删除链接 → 退出码 1；
3. PAGES 是导航唯一数据源（派生结果一致）。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

from nom.pages import PAGES, Page

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PY = ROOT / "scripts" / "check_nav.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("nom_check_nav", SCRIPT_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def nav() -> ModuleType:
    return _load()


def _page(route: str, template: str) -> Page:
    return Page(route=route, name=route, icon="dashboard", requires_auth=True, template=template)


def test_script_exists() -> None:
    assert SCRIPT_PY.is_file()


def test_real_repo_passes(nav: ModuleType) -> None:
    """齐全 → 退出码 0。"""
    issues = nav.evaluate(ROOT)
    assert issues == [], "真实仓库存在导航问题: " + "; ".join(str(i) for i in issues)
    assert nav.exit_code(issues) == 0


def test_main_returns_zero(nav: ModuleType) -> None:
    assert nav.main([]) == 0


def test_missing_template_returns_one(nav: ModuleType, tmp_path: Path) -> None:
    """故意缺模板 → 非空问题 → 退出码 1。"""
    pages = [_page("/ghost", "ghost.html")]
    issues = nav.evaluate_parts(
        pages=pages,
        templates_dir=tmp_path,
        backend_routes={"/ghost"},
        nav_pages=nav.derive_nav(pages),
        scan_dirs=[tmp_path],
    )
    assert any(item.check == "template" for item in issues)
    assert nav.exit_code(issues) == 1


def test_nav_missing_entry_returns_one(nav: ModuleType, tmp_path: Path) -> None:
    """导航缺项 → 退出码 1。"""
    pages = [_page("/a", "a.html"), _page("/b", "b.html")]
    for page in pages:
        (tmp_path / page.template).write_text("<html></html>", encoding="utf-8")
    issues = nav.evaluate_parts(
        pages=pages,
        templates_dir=tmp_path,
        backend_routes={"/a", "/b"},
        nav_pages=nav.derive_nav(pages)[:1],
        scan_dirs=[tmp_path],
    )
    assert any(item.check == "nav" for item in issues)
    assert nav.exit_code(issues) == 1


def test_backend_missing_route_returns_one(nav: ModuleType, tmp_path: Path) -> None:
    """后端未注册页面路由 → 退出码 1。"""
    pages = [_page("/a", "a.html")]
    (tmp_path / "a.html").write_text("<html></html>", encoding="utf-8")
    issues = nav.evaluate_parts(
        pages=pages,
        templates_dir=tmp_path,
        backend_routes=set(),
        nav_pages=nav.derive_nav(pages),
        scan_dirs=[tmp_path],
    )
    assert any(item.check == "backend" for item in issues)
    assert nav.exit_code(issues) == 1


def test_banned_dead_link_returns_one(nav: ModuleType, tmp_path: Path) -> None:
    """残留 /settings/password → 退出码 1。"""
    (tmp_path / "stale.html").write_text(
        '<a href="/settings/password">旧改密链接</a>', encoding="utf-8"
    )
    pages = [_page("/a", "a.html")]
    (tmp_path / "a.html").write_text("<html></html>", encoding="utf-8")
    issues = nav.evaluate_parts(
        pages=pages,
        templates_dir=tmp_path,
        backend_routes={"/a"},
        nav_pages=nav.derive_nav(pages),
        scan_dirs=[tmp_path],
    )
    assert any(item.check == "banned" for item in issues)
    assert nav.exit_code(issues) == 1


def test_derive_nav_is_subset_of_pages(nav: ModuleType) -> None:
    """导航项必须来自 PAGES，且排除登录/设置/详情页。"""
    derived = nav.derive_nav(PAGES)
    routes = {item["route"] for item in derived}
    assert routes <= {page.route for page in PAGES}
    assert "/login" not in routes
    assert "/settings" not in routes
    assert "/equipment/{equipment_id}" not in routes
    assert "/dashboard" in routes
