"""导航死链校验器集成与辅助测试（F-DASH-01）。

覆盖场景：
1. 集成测试：完整检查流程
2. 提取函数测试：从源码提取路由
3. 数据类测试：LinkCheckResult 等
"""

from __future__ import annotations

from pathlib import Path

from nom.application.link_checker import (
    LinkChecker,
    LinkCheckResult,
    extract_nav_pages,
    extract_pages_routes,
)

# 测试数据根目录
ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
PAGES_INIT = ROOT / "src" / "nom" / "pages" / "__init__.py"
PAGES_ROUTES = ROOT / "src" / "nom" / "api" / "routes" / "pages.py"


class TestExtractFunctions:
    """提取函数测试。"""

    def test_extract_pages_routes(self) -> None:
        """从 pages/__init__.py 提取路由。"""
        routes = extract_pages_routes(PAGES_INIT)
        assert isinstance(routes, set)
        assert len(routes) > 0
        assert "/dashboard" in routes
        assert "/login" in routes
        assert "/equipment/{equipment_id}" in routes

    def test_extract_nav_pages(self) -> None:
        """从 pages.py 提取导航路由。"""
        routes = extract_nav_pages(PAGES_ROUTES)
        assert isinstance(routes, set)
        assert len(routes) > 0
        assert "/dashboard" in routes
        assert "/settings" not in routes

    def test_extract_pages_routes_returns_empty_for_missing_file(self) -> None:
        """文件不存在时返回空集合。"""
        routes = extract_pages_routes(Path("/nonexistent/file.py"))
        assert routes == set()


class TestLinkCheckResult:
    """LinkCheckResult 数据类测试。"""

    def test_result_creation(self) -> None:
        """创建 LinkCheckResult 实例。"""
        result = LinkCheckResult(
            ok=True,
            total_files_scanned=12,
            total_links_found=25,
            dead_links=[],
        )
        assert result.ok is True
        assert result.total_files_scanned == 12
        assert result.total_links_found == 25
        assert result.dead_links == []


class TestIntegration:
    """集成测试。"""

    def test_full_check(self) -> None:
        """完整检查流程。"""
        pages_routes = extract_pages_routes(PAGES_INIT)
        nav_pages = extract_nav_pages(PAGES_ROUTES)
        checker = LinkChecker(
            templates_dir=TEMPLATES,
            pages_routes=pages_routes,
            nav_pages=nav_pages,
        )
        result = checker.check()

        assert isinstance(result, LinkCheckResult)
        assert result.total_files_scanned > 0
        assert result.total_links_found > 0

        # 当前项目中不应有死链
        assert result.ok, f"发现死链: {[(dl.source_file, dl.href) for dl in result.dead_links]}"

    def test_all_templates_exist(self) -> None:
        """所有 PAGES 模板文件存在。"""
        pages_routes = extract_pages_routes(PAGES_INIT)

        # 路由到模板名的特殊映射（下划线 vs 连字符）
        route_to_template: dict[str, str] = {
            "/self-check": "self_check.html",
        }

        for route in pages_routes:
            # 动态路由不检查模板文件
            if "{" in route or "}" in route:
                continue

            # 根路径重定向到 dashboard
            if route == "/":
                continue

            # 使用特殊映射或默认推断
            template_name = route_to_template.get(route, route.lstrip("/") + ".html")
            template_path = TEMPLATES / template_name

            assert template_path.exists(), f"路由 {route} 对应的模板文件 {template_name} 不存在"
