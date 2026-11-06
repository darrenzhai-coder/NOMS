"""页面路由（Jinja2 服务端渲染）。

将 10 个页面模板注册为 FastAPI 路由，
所有页面由 Jinja2 模板渲染，静态资源由 StaticFiles 提供。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from nom.application.config import Settings

_LOGGER = logging.getLogger("nom.api.routes.pages")


def create_pages_router(
    templates_dir: Path,
    static_dir: Path,
    settings: Settings,
) -> tuple[Any, Jinja2Templates]:
    """创建页面路由与 Jinja2 模板引擎。

    返回:
        (router, templates): APIRouter 实例与 Jinja2Templates 实例
    """
    from fastapi import APIRouter

    router = APIRouter()
    templates = Jinja2Templates(directory=str(templates_dir))

    # 挂载静态资源
    router.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # 公共模板上下文
    @router.middleware("http")
    async def add_template_context(request: Request, call_next):
        """为所有页面注入公共上下文。"""
        request.state.app_name = settings.app.name
        request.state.app_version = settings.app.version
        request.state.csrf_token = "TODO"  # 由 CSRF 中间件注入
        return await call_next(request)

    # ------------------------------------------------------------------
    # 10 个页面路由
    # ------------------------------------------------------------------

    @router.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index(request: Request) -> RedirectResponse:
        """根路径重定向到 /dashboard。"""
        return RedirectResponse(url="/dashboard", status_code=302)

    @router.get("/login", response_class=HTMLResponse, name="login")
    async def login_page(request: Request) -> Any:
        """登录页。"""
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    @router.get("/dashboard", response_class=HTMLResponse, name="dashboard")
    async def dashboard_page(request: Request) -> Any:
        """首页态势。"""
        return templates.TemplateResponse(
            "dashboard.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    @router.get("/equipment", response_class=HTMLResponse, name="equipment")
    async def equipment_page(request: Request) -> Any:
        """设备台账。"""
        return templates.TemplateResponse(
            "equipment.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    @router.get("/equipment/{equipment_id}", response_class=HTMLResponse, name="equipment_detail")
    async def equipment_detail_page(request: Request, equipment_id: str) -> Any:
        """设备 360 详情。"""
        return templates.TemplateResponse(
            "equipment_detail.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
                "equipment_id": equipment_id,
            },
        )

    @router.get("/warnings", response_class=HTMLResponse, name="warnings")
    async def warnings_page(request: Request) -> Any:
        """预警待办。"""
        return templates.TemplateResponse(
            "warnings.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    @router.get("/diagnosis/{diagnosis_id}", response_class=HTMLResponse, name="diagnosis_detail")
    async def diagnosis_detail_page(request: Request, diagnosis_id: str) -> Any:
        """诊断详情。"""
        return templates.TemplateResponse(
            "diagnosis_detail.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
                "diagnosis_id": diagnosis_id,
            },
        )

    @router.get("/analysis", response_class=HTMLResponse, name="analysis")
    async def analysis_page(request: Request) -> Any:
        """分析与节能。"""
        return templates.TemplateResponse(
            "analysis.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    @router.get("/reports", response_class=HTMLResponse, name="reports")
    async def reports_page(request: Request) -> Any:
        """报告。"""
        return templates.TemplateResponse(
            "reports.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    @router.get("/settings", response_class=HTMLResponse, name="settings")
    async def settings_page(request: Request) -> Any:
        """设置。"""
        return templates.TemplateResponse(
            "settings.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    @router.get("/self-check", response_class=HTMLResponse, name="self_check")
    async def self_check_page(request: Request) -> Any:
        """自检与平台信息。"""
        return templates.TemplateResponse(
            "self_check.html",
            {
                "request": request,
                "app_name": settings.app.name,
                "app_version": settings.app.version,
            },
        )

    _LOGGER.debug("页面路由已注册：10 个页面")
    return router, templates