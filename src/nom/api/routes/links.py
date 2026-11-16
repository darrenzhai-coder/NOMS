"""导航死链校验 API（F-DASH-01 / GB/T 46129—2025 7.5.1）。

提供两个端点：
- GET /api/links/check：执行死链检查，返回死链清单
- GET /api/links/sidebar：返回 _NAV_PAGES 与 PAGES 一致性检查结果
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.link_checker import (
    LinkChecker,
    extract_nav_pages,
    extract_pages_routes,
)

_LOGGER = logging.getLogger("nom.api.routes.links")


def create_links_router(
    *,
    templates_dir: Path,
    pages_init: Path,
    pages_routes: Path,
) -> APIRouter:
    """创建导航死链校验路由。

    参数:
        templates_dir: 模板目录
        pages_init: pages/__init__.py 路径
        pages_routes: api/routes/pages.py 路径
    """
    router = APIRouter(tags=["导航"])

    @router.get(
        "/api/links/check",
        response_model=Envelope,
        summary="死链检查",
        description="扫描所有模板文件中的死链，返回死链清单。",
    )
    async def check_links() -> Envelope:
        """执行死链检查。"""
        pages_routes_set = extract_pages_routes(pages_init)
        checker = LinkChecker(
            templates_dir=templates_dir,
            pages_routes=pages_routes_set,
        )
        result = checker.check()

        data = {
            "ok": result.ok,
            "total_files_scanned": result.total_files_scanned,
            "total_links_found": result.total_links_found,
            "dead_links": [
                {
                    "source_file": dl.source_file,
                    "line": dl.line,
                    "href": dl.href,
                    "target_route": dl.target_route,
                    "reason": dl.reason,
                }
                for dl in result.dead_links
            ],
        }

        return Envelope.success(data=data)

    @router.get(
        "/api/links/sidebar",
        response_model=Envelope,
        summary="侧边栏一致性检查",
        description="返回 _NAV_PAGES 与 PAGES 注册表一致性检查结果。",
    )
    async def check_sidebar() -> Envelope:
        """检查侧边栏一致性。"""
        pages_routes_set = extract_pages_routes(pages_init)
        nav_pages_set = extract_nav_pages(pages_routes)

        checker = LinkChecker(
            templates_dir=templates_dir,
            pages_routes=pages_routes_set,
            nav_pages=nav_pages_set,
        )
        result = checker.check_sidebar_consistency()

        data = {
            "ok": result.ok,
            "nav_pages": result.nav_pages,
            "pages_registry": result.pages_registry,
            "missing_in_nav": result.missing_in_nav,
            "extra_in_nav": result.extra_in_nav,
            "orphan_routes": result.orphan_routes,
        }

        return Envelope.success(data=data)

    return router
