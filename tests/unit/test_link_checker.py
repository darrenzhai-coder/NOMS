"""导航死链校验器单元测试（F-DASH-01 / GB/T 46129—2025 7.5.1）。

覆盖场景：
1. 死链检测：扫描模板文件中的死链
2. 侧边栏一致性：_NAV_PAGES 与 PAGES 一致性检查
3. 边界情况：空链接、外部链接、API 路由、动态路由
4. 特殊字符：锚点、查询参数
"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom.application.link_checker import (
    DeadLink,
    LinkChecker,
    SidebarConsistency,
    extract_nav_pages,
    extract_pages_routes,
)

# 测试数据根目录
ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
PAGES_INIT = ROOT / "src" / "nom" / "pages" / "__init__.py"
PAGES_ROUTES = ROOT / "src" / "nom" / "api" / "routes" / "pages.py"


class TestDeadLinkDataclass:
    """DeadLink 数据类测试。"""

    def test_dead_link_creation(self) -> None:
        """创建 DeadLink 实例。"""
        dl = DeadLink(
            source_file="templates/test.html",
            line=10,
            href="/nonexistent",
            target_route="/nonexistent",
            reason="路由未定义",
        )
        assert dl.source_file == "templates/test.html"
        assert dl.line == 10
        assert dl.href == "/nonexistent"
        assert dl.target_route == "/nonexistent"
        assert dl.reason == "路由未定义"

    def test_dead_link_frozen(self) -> None:
        """DeadLink 是不可变的。"""
        dl = DeadLink(
            source_file="x.html",
            line=1,
            href="/a",
            target_route="/a",
            reason="r",
        )
        with pytest.raises((AttributeError, TypeError)):
            dl.source_file = "changed.html"  # type: ignore[misc]


class TestLinkCheckerInit:
    """LinkChecker 初始化测试。"""

    def test_init_with_valid_paths(self) -> None:
        """使用有效路径初始化。"""
        checker = LinkChecker(
            templates_dir=TEMPLATES,
            pages_routes={"/dashboard", "/login"},
            nav_pages={"/dashboard"},
        )
        assert checker._templates_dir == TEMPLATES
        assert checker._pages_routes == {"/dashboard", "/login"}
        assert checker._nav_pages == {"/dashboard"}

    def test_scan_nonexistent_dir(self) -> None:
        """扫描不存在的目录返回空列表。"""
        checker = LinkChecker(
            templates_dir=Path("/nonexistent/templates"),
            pages_routes={"/dashboard"},
        )
        result = checker.scan_all_templates()
        assert result == []


class TestLinkNormalization:
    """链接规范化测试。"""

    @pytest.mark.parametrize(
        "href, expected",
        [
            ("/dashboard", "/dashboard"),
            ("/settings#personal", "/settings"),
            ("/equipment?id=123", "/equipment"),
            ("/warnings#active?tab=alerts", "/warnings"),
            ("", ""),
            ("https://example.com", "https://example.com"),
            ("#anchor", ""),  # 纯锚点被规范化为空
            ("javascript:void(0)", "javascript:void(0)"),
        ],
    )
    def test_normalize_href(self, href: str, expected: str) -> None:
        """链接规范化正确处理锚点和查询参数。"""
        checker = LinkChecker(templates_dir=TEMPLATES, pages_routes=set())
        assert checker._normalize_href(href) == expected


class TestDeadLinkDetection:
    """死链检测测试。"""

    def test_scan_templates_returns_list(self) -> None:
        """扫描模板返回列表。"""
        pages_routes = extract_pages_routes(PAGES_INIT)
        checker = LinkChecker(
            templates_dir=TEMPLATES,
            pages_routes=pages_routes,
        )
        result = checker.scan_all_templates()
        assert isinstance(result, list)

    def test_no_dead_links_in_valid_templates(self) -> None:
        """有效模板中无死链。"""
        pages_routes = extract_pages_routes(PAGES_INIT)
        nav_pages = extract_nav_pages(PAGES_ROUTES)
        checker = LinkChecker(
            templates_dir=TEMPLATES,
            pages_routes=pages_routes,
            nav_pages=nav_pages,
        )
        result = checker.check()

        # 当前模板中不应有死链
        assert result.ok, f"发现死链: {result.dead_links}"
        assert result.total_files_scanned > 0
        assert result.total_links_found > 0

    def test_detects_dead_link(self, tmp_path: Path) -> None:
        """检测死链。"""
        # 创建包含死链的测试模板
        template = tmp_path / "test_dead_link.html"
        template.write_text(
            '&lt;a href="/nonexistent-page"&gt;死链测试&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes={"/dashboard", "/login"},
        )
        result = checker.scan_all_templates()

        assert len(result) == 1
        assert result[0].href == "/nonexistent-page"
        assert result[0].target_route == "/nonexistent-page"
        assert "路由" in result[0].reason or "未定义" in result[0].reason

    def test_ignores_external_links(self, tmp_path: Path) -> None:
        """忽略外部链接。"""
        template = tmp_path / "test_external.html"
        template.write_text(
            '&lt;a href="https://example.com"&gt;外部链接&lt;/a&gt;\n'
            '&lt;a href="mailto:test@example.com"&gt;邮件链接&lt;/a&gt;\n'
            '&lt;a href="javascript:void(0)"&gt;JS 链接&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes=set(),
        )
        result = checker.scan_all_templates()

        assert result == []

    def test_ignores_api_routes(self, tmp_path: Path) -> None:
        """忽略 API 路由。"""
        template = tmp_path / "test_api.html"
        template.write_text(
            '&lt;a href="/api/health"&gt;健康检查&lt;/a&gt;\n'
            '&lt;a href="/api/auth/login"&gt;登录 API&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes=set(),
        )
        result = checker.scan_all_templates()

        assert result == []

    def test_ignores_static_resources(self, tmp_path: Path) -> None:
        """忽略静态资源。"""
        template = tmp_path / "test_static.html"
        template.write_text(
            '&lt;a href="/static/css/base.css"&gt;CSS 文件&lt;/a&gt;\n'
            '&lt;a href="/static/js/app.js"&gt;JS 文件&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes=set(),
        )
        result = checker.scan_all_templates()

        assert result == []

    def test_ignores_dynamic_routes(self, tmp_path: Path) -> None:
        """忽略动态路由。"""
        template = tmp_path / "test_dynamic.html"
        template.write_text(
            '&lt;a href="/equipment/{equipment_id}"&gt;设备详情&lt;/a&gt;\n'
            '&lt;a href="/diagnosis/{diagnosis_id}"&gt;诊断详情&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes=set(),
        )
        result = checker.scan_all_templates()

        assert result == []

    def test_ignores_anchors(self, tmp_path: Path) -> None:
        """忽略纯锚点链接。"""
        template = tmp_path / "test_anchor.html"
        template.write_text(
            '&lt;a href="#personal"&gt;个人信息锚点&lt;/a&gt;\n'
            '&lt;a href="#security"&gt;安全锚点&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes=set(),
        )
        result = checker.scan_all_templates()

        assert result == []

    def test_ignores_root_redirect(self, tmp_path: Path) -> None:
        """忽略根路径重定向。"""
        template = tmp_path / "test_root.html"
        template.write_text(
            '&lt;a href="/"&gt;首页&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes=set(),
        )
        result = checker.scan_all_templates()

        assert result == []

    def test_detects_dead_link_with_anchor(self, tmp_path: Path) -> None:
        """检测带锚点的死链。"""
        template = tmp_path / "test_dead_anchor.html"
        template.write_text(
            '&lt;a href="/nonexistent#section"&gt;带锚点的死链&lt;/a&gt;',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes={"/dashboard"},
        )
        result = checker.scan_all_templates()

        assert len(result) == 1
        assert result[0].href == "/nonexistent#section"
        assert result[0].target_route == "/nonexistent"


class TestSidebarConsistency:
    """侧边栏一致性测试。"""

    def test_sidebar_consistency_structure(self) -> None:
        """侧边栏一致性结果结构正确。"""
        pages_routes = extract_pages_routes(PAGES_INIT)
        nav_pages = extract_nav_pages(PAGES_ROUTES)
        checker = LinkChecker(
            templates_dir=TEMPLATES,
            pages_routes=pages_routes,
            nav_pages=nav_pages,
        )
        result = checker.check_sidebar_consistency()

        assert isinstance(result, SidebarConsistency)
        assert isinstance(result.ok, bool)
        assert isinstance(result.nav_pages, list)
        assert isinstance(result.pages_registry, list)
        assert isinstance(result.missing_in_nav, list)
        assert isinstance(result.extra_in_nav, list)
        assert isinstance(result.orphan_routes, list)

    def test_nav_pages_subset_of_pages(self) -> None:
        """导航页面应该是 PAGES 的子集。"""
        pages_routes = extract_pages_routes(PAGES_INIT)
        nav_pages = extract_nav_pages(PAGES_ROUTES)

        # 导航中的路由都应在 PAGES 中
        extra = nav_pages - pages_routes
        assert extra == set(), f"导航中存在 PAGES 未注册的路由: {extra}"

    def test_settings_not_in_nav(self) -> None:
        """设置页不在左侧导航中。"""
        nav_pages = extract_nav_pages(PAGES_ROUTES)
        assert "/settings" not in nav_pages

    def test_dynamic_routes_not_in_nav(self) -> None:
        """动态详情页不在左侧导航中。"""
        nav_pages = extract_nav_pages(PAGES_ROUTES)
        assert "/equipment/{equipment_id}" not in nav_pages
        assert "/diagnosis/{diagnosis_id}" not in nav_pages
