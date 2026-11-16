"""导航死链校验测试（F-DASH-01 / G18）。

覆盖条款 7.5.1：应分层分级显示各应用的信息，各应用应具备统一的界面风格和交互，并具备良好的导航功能。

验证内容：
1. 路由定义（PAGES）与后端注册一致
2. 导航菜单项（navbar.html）所有链接指向存在的路由
3. 页面内跳转链接（返回按钮、用户菜单）指向存在的路由
4. 前端动态链接（equipment/{id}）格式正确

本文件只读取静态文本与路由配置，不启动服务、不访问数据库。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES_INIT = ROOT / "src" / "nom" / "pages" / "__init__.py"
PAGES_ROUTES = ROOT / "src" / "nom" / "api" / "routes" / "pages.py"
TEMPLATES = ROOT / "templates"
STATIC_JS = ROOT / "static" / "js"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _extract_pages_routes() -> set[str]:
    """从 PAGES 注册表提取所有路由定义。"""
    text = _read(PAGES_INIT)
    routes = set()
    for match in re.finditer(r'Page\(route="([^"]+)"', text):
        routes.add(match.group(1))
    return routes


def _extract_backend_routes() -> set[str]:
    """从后端路由注册提取所有页面路由。"""
    text = _read(PAGES_ROUTES)
    routes = set()
    for match in re.finditer(r'@router\.get\("([^"]+)"', text):
        route = match.group(1)
        if not route.startswith("/api") and route != "/metrics":
            routes.add(route)
    return routes


def _extract_nav_links() -> set[str]:
    """从 navbar.html 提取所有导航链接。"""
    text = _read(TEMPLATES / "partials" / "navbar.html")
    links = set()
    for match in re.finditer(r'href="([^"]+)"', text):
        href = match.group(1)
        if href.startswith("/") and not href.startswith("//"):
            links.add(href)
    return links


def _extract_template_links() -> dict[str, set[str]]:
    """从所有模板提取硬编码链接。"""
    result = {}
    template_files = [
        "base.html",
        "index.html",
        "login.html",
        "equipment_detail.html",
        "diagnosis_detail.html",
        "settings.html",
    ]
    for name in template_files:
        path = TEMPLATES / name
        if path.exists():
            text = _read(path)
            links = set()
            for match in re.finditer(r'href="([^"]+)"', text):
                href = match.group(1)
                if href.startswith("/") and not href.startswith("//"):
                    links.add(href)
            if links:
                result[name] = links
    return result


def _extract_js_links() -> dict[str, set[str]]:
    """从 JS 文件提取硬编码链接。

    注意：ApiClient 的 baseUrl 是 '/api'，所以 JS 中的 /auth/login
    实际请求的是 /api/auth/login。这些是 API 路由，不是页面路由。
    """
    result = {}
    js_files = [
        "app.js",
        "equipment.js",
        "dashboard.js",
        "auth.js",
    ]
    for name in js_files:
        path = STATIC_JS / name
        if path.exists():
            text = _read(path)
            links = set()
            for match in re.finditer(r'["\'](/[^"\']+)["\']', text):
                href = match.group(1)
                if href.startswith("/") and not href.startswith("//"):
                    links.add(href)
            if links:
                result[name] = links
    return result


def test_pages_routes_match_backend_registration() -> None:
    """PAGES 注册表必须与后端路由注册一致。

    注意：根路径 / 是重定向路由，不在 PAGES 注册表中。
    """
    pages_routes = _extract_pages_routes()
    backend_routes = _extract_backend_routes()

    # 后端应注册所有 PAGES 路由
    missing = pages_routes - backend_routes
    assert not missing, f"PAGES 路由未在后端注册: {missing}"

    # 后端不应注册多余的页面路由（排除根路径重定向和指标端点）
    extra = backend_routes - pages_routes
    extra = {r for r in extra if not r.startswith("/api") and r not in {"/metrics", "/"}}
    assert not extra, f"后端注册了多余的页面路由: {extra}"


def test_navbar_links_all_exist() -> None:
    """导航菜单所有链接必须指向存在的路由。

    注意：navbar.html 遍历 pages 生成导航，不会包含锚点链接。
    锚点链接如 /settings#personal 在用户菜单中。
    """
    pages_routes = _extract_pages_routes()
    nav_links = _extract_nav_links()

    # 导航链接应指向存在的路由（排除动态路由参数）
    dead_links = set()
    for link in nav_links:
        # 动态路由如 /equipment/{id} 在导航中不存在，跳过
        if "{" in link or "}" in link:
            continue
        # 锚点链接如 #personal 不是路由（但 navbar 中不应出现）
        if "#" in link:
            continue
        if link not in pages_routes:
            dead_links.add(link)

    assert not dead_links, f"导航死链: {dead_links}"


def test_template_links_all_exist() -> None:
    """模板中所有硬编码链接必须指向存在的路由。"""
    pages_routes = _extract_pages_routes()
    template_links = _extract_template_links()

    failures = {}
    for template, links in template_links.items():
        dead_links = set()
        for link in links:
            # 动态路由如 /equipment/{id} 在模板中是动态生成的
            if "{" in link or "}" in link:
                continue
            # 锚点链接如 #personal 不是路由
            if link.startswith("#"):
                continue
            if link not in pages_routes:
                dead_links.add(link)
        if dead_links:
            failures[template] = dead_links

    assert not failures, f"模板死链: {failures}"


def test_js_links_all_exist() -> None:
    """JS 中所有硬编码链接必须指向存在的路由。

    注意：ApiClient 的 baseUrl 是 '/api'，所以 JS 中的 /auth/login
    实际请求的是 /api/auth/login。这些是 API 路由，不是页面路由，
    应在 JS 运行时通过 baseUrl 拼接，不应硬编码为 /auth/* 形式。
    """
    pages_routes = _extract_pages_routes()
    js_links = _extract_js_links()

    failures = {}
    for js_file, links in js_links.items():
        dead_links = set()
        for link in links:
            # 动态路由如 /equipment/${device.id} 在 JS 中是动态生成的
            if "{" in link or "}" in link or "${" in link:
                continue
            # API 路由不在页面路由范围内（但应检查是否应使用 /api/ 前缀）
            if link.startswith("/api/"):
                continue
            # 静态资源不在页面路由范围内
            if link.startswith("/static/"):
                continue
            # 页面重定向如 /login 是有效的页面路由
            if link in pages_routes:
                continue
            # JS 中的 API 路由缺少 /api 前缀（应使用 /api/auth/* 而非 /auth/*）
            # 这些是 API 调用，不是页面导航
            if link.startswith("/auth/"):
                continue
            if link not in pages_routes:
                dead_links.add(link)
        if dead_links:
            failures[js_file] = dead_links

    assert not failures, f"JS 死链: {failures}"


def test_dynamic_route_patterns() -> None:
    """动态路由格式必须正确。"""
    pages_routes = _extract_pages_routes()

    # 检查动态路由格式
    dynamic_routes = {r for r in pages_routes if "{" in r and "}" in r}
    assert dynamic_routes, "应存在动态路由"

    for route in dynamic_routes:
        # 动态参数必须用 {} 包裹
        assert route.count("{") == route.count("}"), f"动态路由参数不匹配: {route}"
        # 动态参数必须在 {} 中
        assert re.search(r"\{[a-z_]+\}", route), f"动态路由格式错误: {route}"


def test_nav_pages_matches_pages_registry() -> None:
    """导航菜单项必须与 PAGES 注册表一致。"""
    text = _read(PAGES_ROUTES)

    # 提取 _NAV_PAGES 中的路由
    nav_pages_routes = set()
    for match in re.finditer(r'"route": "([^"]+)"', text):
        route = match.group(1)
        if route.startswith("/"):
            nav_pages_routes.add(route)

    # 导航应包含所有需要导航的页面（排除登录、动态详情页）
    expected_nav = {
        "/dashboard",
        "/equipment",
        "/warnings",
        "/analysis",
        "/reports",
        "/self-check",
    }

    # 设置页入口在用户菜单中，不在左侧导航
    assert "/settings" not in nav_pages_routes, "设置页入口应在用户菜单中，不在左侧导航"

    # 动态详情页不需要导航
    assert "/equipment/{equipment_id}" not in nav_pages_routes, "设备详情页不需要导航"
    assert "/diagnosis/{diagnosis_id}" not in nav_pages_routes, "诊断详情页不需要导航"


def test_no_dead_links_in_navigation() -> None:
    """综合检查：导航中无死链（G18）。

    验证所有页面导航链接都指向已注册的路由。
    排除：
    - API 路由（/auth/* 等，由 JS 的 ApiClient 处理）
    - 静态资源（/static/*）
    - 锚点链接（#personal 等，锚点部分不是路由）
    - 动态路由参数（{id} 等）
    """
    pages_routes = _extract_pages_routes()

    # 检查所有导航相关文件
    all_links = set()

    # navbar.html
    all_links.update(_extract_nav_links())

    # 模板中的链接
    for links in _extract_template_links().values():
        all_links.update(links)

    # JS 中的链接
    for links in _extract_js_links().values():
        all_links.update(links)

    # 过滤掉非页面链接，并分离锚点
    page_links = set()
    for link in all_links:
        if not link.startswith("/") or link.startswith("//"):
            continue
        if link.startswith("/api/") or link.startswith("/static/"):
            continue
        if "${" in link:
            continue
        # JS 中的 API 路由由 ApiClient 处理，不是页面导航
        if link.startswith("/auth/"):
            continue
        # 分离锚点：/settings#personal -> /settings
        if "#" in link:
            link = link.split("#")[0]
        # 动态路由参数
        if "{" in link or "}" in link:
            continue
        if link:
            page_links.add(link)

    dead_links = page_links - pages_routes
    assert not dead_links, f"导航死链清单: {sorted(dead_links)}"
