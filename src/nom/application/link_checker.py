"""导航死链校验器（F-DASH-01 / GB/T 46129—2025 7.5.1）。

扫描 templates/ 中所有 .html 的 ``a href`` 与前端路由注册比对，
输出死链清单。

不启动服务、不访问数据库，只读取静态文件。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger("nom.application.link_checker")


@dataclass(frozen=True, slots=True)
class DeadLink:
    """死链记录。"""

    source_file: str  # 来源文件（相对路径）
    line: int  # 行号（1-based）
    href: str  # 原始 href 值
    target_route: str  # 目标路由（已去除锚点）
    reason: str  # 原因说明


@dataclass(frozen=True, slots=True)
class SidebarConsistency:
    """侧边栏一致性检查结果。"""

    ok: bool
    nav_pages: list[dict[str, Any]]  # _NAV_PAGES 内容
    pages_registry: list[dict[str, Any]]  # PAGES 注册表内容
    missing_in_nav: list[str]  # PAGES 中有但导航中没有的路由
    extra_in_nav: list[str]  # 导航中有但 PAGES 中没有的路由
    orphan_routes: list[str]  # 孤立路由（既不在 PAGES 也不在导航中）


@dataclass(frozen=True, slots=True)
class LinkCheckResult:
    """死链检查结果。"""

    ok: bool
    total_files_scanned: int
    total_links_found: int
    dead_links: list[DeadLink] = field(default_factory=list)
    sidebar_consistency: SidebarConsistency | None = None


# 匹配 HTML 中的 href 属性（排除 javascript: 和 mailto: 等）
_HREF_PATTERN = re.compile(r'href=["\']([^"\']+)["\']')

# 匹配动态路由参数 {param}
_DYN_PARAM_PATTERN = re.compile(r"\{[a-z_]+\}")


class LinkChecker:
    """导航死链校验器。

    参数:
        templates_dir: 模板目录（包含 .html 文件）
        pages_routes: PAGES 注册表中的路由集合
        nav_pages: _NAV_PAGES 中的路由集合（用于侧边栏一致性检查）
    """

    def __init__(
        self,
        templates_dir: Path,
        pages_routes: set[str],
        nav_pages: set[str] | None = None,
    ) -> None:
        self._templates_dir = templates_dir
        self._pages_routes = pages_routes
        self._nav_pages = nav_pages or set()

    def scan_all_templates(self) -> list[DeadLink]:
        """扫描所有模板文件中的死链。

        返回:
            死链清单（按文件、行号排序）
        """
        dead_links: list[DeadLink] = []

        if not self._templates_dir.is_dir():
            _LOGGER.warning("模板目录不存在：%s", self._templates_dir)
            return dead_links

        for html_file in sorted(self._templates_dir.glob("*.html")):
            dead_links.extend(self._scan_file(html_file))

        return sorted(dead_links, key=lambda d: (d.source_file, d.line))

    def _scan_file(self, file_path: Path) -> list[DeadLink]:
        """扫描单个模板文件中的死链。"""
        dead_links: list[DeadLink] = []

        try:
            text = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            _LOGGER.warning("无法读取文件 %s：%r", file_path, exc)
            return dead_links

        rel_path = self._templates_dir.name + "/" + file_path.name

        for line_num, line in enumerate(text.splitlines(), start=1):
            for match in _HREF_PATTERN.finditer(line):
                href = match.group(1)
                target = self._normalize_href(href)

                if self._is_dead_link(target):
                    dead_links.append(
                        DeadLink(
                            source_file=rel_path,
                            line=line_num,
                            href=href,
                            target_route=target,
                            reason=self._explain_dead_reason(target),
                        )
                    )

        return dead_links

    def _normalize_href(self, href: str) -> str:
        """标准化 href 为目标路由。

        - 去除锚点（#anchor）
        - 去除查询参数（?query=value）
        - 保留动态路由参数（{id}）
        """
        if not href:
            return href

        # 去除锚点
        if "#" in href:
            href = href.split("#", 1)[0]

        # 去除查询参数
        if "?" in href:
            href = href.split("?", 1)[0]

        return href.strip()

    def _is_dead_link(self, target: str) -> bool:
        """判断目标路由是否为死链。"""
        # 空链接不视为死链
        if not target:
            return False

        # 非页面链接（外部链接、API、静态资源、锚点）不检查
        if not target.startswith("/"):
            return False

        # 协议相对链接
        if target.startswith("//"):
            return False

        # API 路由
        if target.startswith("/api/"):
            return False

        # 静态资源
        if target.startswith("/static/"):
            return False

        # 根路径重定向
        if target == "/":
            return False

        # 动态路由：检查模板是否匹配
        if "{" in target or "}" in target:
            # 动态路由参数在模板中是动态生成的，不检查
            return False

        # 检查是否在 PAGES 路由中
        return target not in self._pages_routes

    def _explain_dead_reason(self, target: str) -> str:
        """解释死链原因。"""
        if not target:
            return "空链接"
        if target.startswith("/api/"):
            return "API 路由，不应作为页面导航链接"
        if target.startswith("/static/"):
            return "静态资源，不应作为页面导航链接"
        return f"路由 {target!r} 未在 PAGES 注册表中定义"

    def check_sidebar_consistency(self) -> SidebarConsistency:
        """检查侧边栏导航与 PAGES 注册表的一致性。"""
        nav_set = self._nav_pages
        pages_set = self._pages_routes

        # 导航中应该包含的页面（排除登录、动态详情页、设置页）
        # 设置页入口在用户菜单中，不在左侧导航
        expected_nav = {
            r
            for r in pages_set
            if not _DYN_PARAM_PATTERN.search(r) and r not in {"/login", "/", "/settings"}
        }

        missing_in_nav = expected_nav - nav_set
        extra_in_nav = nav_set - pages_set

        # 孤立路由：既不在 PAGES 也不在导航中
        # 这种情况不应该发生，因为 nav_set 是 pages_set 的子集
        orphan_routes: list[str] = []

        return SidebarConsistency(
            ok=not missing_in_nav and not extra_in_nav,
            nav_pages=[{"route": r} for r in sorted(nav_set)],
            pages_registry=[{"route": r} for r in sorted(pages_set)],
            missing_in_nav=sorted(missing_in_nav),
            extra_in_nav=sorted(extra_in_nav),
            orphan_routes=orphan_routes,
        )

    def check(self) -> LinkCheckResult:
        """执行完整检查。"""
        dead_links = self.scan_all_templates()
        sidebar = self.check_sidebar_consistency()

        total_files = sum(1 for _ in self._templates_dir.glob("*.html"))
        total_links = self._count_total_links()

        return LinkCheckResult(
            ok=len(dead_links) == 0 and sidebar.ok,
            total_files_scanned=total_files,
            total_links_found=total_links,
            dead_links=dead_links,
            sidebar_consistency=sidebar,
        )

    def _count_total_links(self) -> int:
        """统计所有链接总数。"""
        count = 0
        if not self._templates_dir.is_dir():
            return 0

        for html_file in self._templates_dir.glob("*.html"):
            try:
                text = html_file.read_text(encoding="utf-8")
                count += len(_HREF_PATTERN.findall(text))
            except OSError:
                pass

        return count


def extract_pages_routes(pages_init: Path) -> set[str]:
    """从 pages/__init__.py 提取 PAGES 路由定义。"""
    if not pages_init.is_file():
        return set()

    text = pages_init.read_text(encoding="utf-8")
    routes: set[str] = set()

    for match in re.finditer(r'Page\(route="([^"]+)"', text):
        routes.add(match.group(1))

    return routes


def extract_nav_pages(pages_routes: Path) -> set[str]:
    """提取左侧导航路由集合。

    导航的唯一数据源是 :func:`nom.pages.build_nav_pages`（由 ``PAGES`` 派生）。
    保留 ``pages_routes`` 参数以兼容既有调用方；若目标文件仍内联
    ``_NAV_PAGES`` 字面量，则优先按字面量解析，便于历史代码迁移。
    """
    if pages_routes.is_file():
        text = pages_routes.read_text(encoding="utf-8")
        routes: set[str] = set()
        for match in re.finditer(r'"route":\s*"([^"]+)"', text):
            route = match.group(1)
            if route.startswith("/") and not route.startswith("/api"):
                routes.add(route)
        if routes:
            return routes

    from nom.pages import build_nav_pages  # 局部导入，避免应用层加载展示层模块

    return {str(item["route"]) for item in build_nav_pages()}
