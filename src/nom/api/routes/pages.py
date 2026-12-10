"""页面路由（Jinja2 服务端渲染）。

将页面模板注册为 FastAPI 路由，
所有页面由 Jinja2 模板渲染，静态资源由 StaticFiles 提供。

``current_user`` 由签名会话 Cookie 解析（与认证路由共用同一套
``derive_session_secret`` + ``parse_session_cookie``），确保左侧导航
在已登录时能正常渲染。
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from nom.application.config import Settings
from nom.application.session_secret import resolve_session_secret
from nom.domain.auth import derive_session_secret, parse_session_cookie
from nom.pages import build_nav_pages
from nom.ports.auth_repository import UserRepository
from nom.ports.clock import Clock

_LOGGER = logging.getLogger("nom.api.routes.pages")

# 导航菜单项（navbar.html 遍历 pages）。
# 唯一数据源是 ``nom.pages.PAGES``：此处不再手工维护第二份清单，
# 由 ``build_nav_pages()`` 派生，``scripts/check_nav.py`` 负责护栏校验。
# 「设置」不属于全局运维导航，入口在左下角用户菜单中，与「个人信息」并列。
# 「大屏监视」为只读全局监视页，投放大屏使用（G14）。
_NAV_PAGES: list[dict[str, Any]] = [dict(item) for item in build_nav_pages()]

# 设置页内的二级分组导航。anchor 必须与 settings.html 中各 section 的 id 一致，
# 只列出当前真实存在的内容，不预留空壳分组。
_SETTINGS_SECTIONS: list[dict[str, str]] = [
    {"anchor": "personal", "icon": "👤", "name": "个人信息"},
    {"anchor": "security", "icon": "🔒", "name": "安全"},
    {"anchor": "notification", "icon": "🔔", "name": "通知"},
    {"anchor": "display", "icon": "🖥️", "name": "显示"},
    {"anchor": "about", "icon": "ℹ️", "name": "关于"},
]

# 管理员专属分组：非管理员不渲染导航与内容（G04/G06/G17）。
_ADMIN_SETTINGS_SECTIONS: list[dict[str, str]] = [
    {"anchor": "platform", "icon": "⚙️", "name": "平台配置"},
    {"anchor": "accounts", "icon": "👥", "name": "账号管理"},
    {"anchor": "audit", "icon": "📜", "name": "审计日志"},
]

# 未登录用户占位对象
_GUEST_USER: dict[str, Any] = {
    "is_authenticated": False,
    "name": "",
    "username": "",
    "email": "",
    "role": "",
    "avatar": None,
}


def _session_secret(settings: Settings) -> bytes:
    """派生会话签名密钥（与 auth.py 保持一致）。"""
    return derive_session_secret(resolve_session_secret(settings))


def _python_version() -> str:
    """返回运行解释器版本（仅用于「关于」栏展示）。"""
    info = sys.version_info
    return f"{info.major}.{info.minor}.{info.micro}"


def _data_dir_name(settings: Settings) -> str:
    """返回数据目录末级名称。

    只暴露目录名，不返回绝对路径（避免在界面上泄露部署路径）。
    ``platform.data_dir`` 为空表示由 ``Platform`` 端口按平台给出默认值。
    """
    data_dir = settings.platform.data_dir
    if data_dir is None:
        return "默认（由运行环境决定）"
    return Path(data_dir).name or "未命名"


def _uptime_seconds(process_started: float | None) -> int:
    """返回本进程已运行秒数。

    ``process_started`` 由 ``bootstrap.serve`` 用同一单调时钟记录；
    未注入（如只读自检或测试）时返回 0，不推断运行状态。
    """
    if process_started is None:
        return 0
    return max(0, int(time.monotonic() - process_started))


def create_pages_router(
    templates_dir: Path,
    static_dir: Path,
    settings: Settings,
    *,
    clock: Clock | None = None,
    auth_repository: UserRepository | None = None,
    process_started: float | None = None,
) -> tuple[Any, Jinja2Templates]:
    """创建页面路由与 Jinja2 模板引擎。

    参数:
        process_started: 进程启动时刻（``time.monotonic()``），用于「关于」栏
            展示本进程已运行时间；未注入时为 0。

    返回:
        (router, templates): APIRouter 实例与 Jinja2Templates 实例
    """
    router = APIRouter()
    templates = Jinja2Templates(directory=str(templates_dir))

    # 静态资源版本：取关键文件最新 mtime，避免前端改动后被浏览器缓存命中旧文件。
    asset_files = [
        static_dir / "css" / "tokens.css",
        static_dir / "css" / "base.css",
        static_dir / "css" / "layout.css",
        static_dir / "css" / "components.css",
        static_dir / "css" / "pages.css",
        static_dir / "js" / "app.js",
        static_dir / "js" / "knowledge.js",
        static_dir / "js" / "components.js",
        static_dir / "js" / "runtime.js",
        static_dir / "js" / "request.js",
        static_dir / "js" / "settings_admin.js",
        static_dir / "js" / "vendor" / "chart.js",
        static_dir / "js" / "vendor" / "three" / "three.bundle.min.js",
        static_dir / "js" / "plant3d.js",
        static_dir / "js" / "plant3d_mapping.js",
        static_dir / "js" / "plant3d_camera.js",
    ]
    asset_version = str(int(max((p.stat().st_mtime for p in asset_files if p.exists()), default=0)))

    def _resolve_user(request: Request) -> dict[str, Any]:
        """从签名会话 Cookie 解析当前用户；失败返回 guest。"""
        if clock is None or auth_repository is None:
            return _GUEST_USER
        cookie_value = request.cookies.get(settings.auth.cookie_name)
        if not cookie_value:
            return _GUEST_USER
        claims = parse_session_cookie(cookie_value, _session_secret(settings), clock.now_utc())
        if claims is None:
            return _GUEST_USER
        row = auth_repository.get_user_by_id(claims.user_id)
        if row is None or not row.is_active or row.session_version != claims.session_version:
            return _GUEST_USER
        return {
            "is_authenticated": True,
            "name": row.username,
            "username": row.username,
            # 用户表当前无邮箱字段（Q-xx 待确认），保留空值避免模板未定义变量。
            "email": "",
            "role": row.role,
            "avatar": None,
        }

    def _ctx(request: Request, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        """构建模板上下文，注入公共变量。

        Starlette >=0.29 的 TemplateResponse(request, name, context) 内部
        会自动将 request 放入 context，此处无需手动添加。
        """
        current_user = _resolve_user(request)
        # 管理员分组插入「关于」之前；非管理员不渲染导航与内容。
        about = [item for item in _SETTINGS_SECTIONS if item["anchor"] == "about"]
        base = [item for item in _SETTINGS_SECTIONS if item["anchor"] != "about"]
        sections = (
            base
            + (list(_ADMIN_SETTINGS_SECTIONS) if current_user["role"] == "admin" else [])
            + about
        )
        ctx: dict[str, Any] = {
            "app_name": settings.app.name,
            "app_version": settings.app.version,
            "version": settings.app.version,
            "asset_version": asset_version,
            # 从 cookie 回填，保证 <meta name="csrf-token"> 与 double-submit 校验一致。
            "csrf_token": request.cookies.get("csrf_token", ""),
            "client_tz": "Asia/Shanghai",
            "current_user": current_user,
            "current_route": request.url.path,
            "pages": _NAV_PAGES,
            "settings_sections": sections,
            "python_version": _python_version(),
            "log_level": settings.logging.level,
            "data_dir_name": _data_dir_name(settings),
            "uptime_seconds": _uptime_seconds(process_started),
        }
        if extra:
            ctx.update(extra)
        return ctx

    # 挂载静态资源
    router.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # ------------------------------------------------------------------
    # 12 个页面路由
    # Starlette >=0.29 API: TemplateResponse(request, name, context)
    # ------------------------------------------------------------------

    @router.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index(request: Request) -> RedirectResponse:
        """根路径重定向到 /dashboard。"""
        return RedirectResponse(url="/dashboard", status_code=302)

    @router.get("/login", response_class=HTMLResponse, name="login")
    async def login_page(request: Request) -> Any:
        """登录页。"""
        return templates.TemplateResponse(request, "login.html", _ctx(request))

    @router.get("/dashboard", response_class=HTMLResponse, name="dashboard")
    async def dashboard_page(request: Request) -> Any:
        """首页态势。"""
        return templates.TemplateResponse(request, "dashboard.html", _ctx(request))

    @router.get("/equipment", response_class=HTMLResponse, name="equipment")
    async def equipment_page(request: Request) -> Any:
        """设备台账。"""
        return templates.TemplateResponse(request, "equipment.html", _ctx(request))

    @router.get("/equipment/{equipment_id}", response_class=HTMLResponse, name="equipment_detail")
    async def equipment_detail_page(request: Request, equipment_id: str) -> Any:
        """设备 360 详情。"""
        return templates.TemplateResponse(
            request,
            "equipment_detail.html",
            _ctx(request, {"equipment_id": equipment_id}),
        )

    @router.get("/warnings", response_class=HTMLResponse, name="warnings")
    async def warnings_page(request: Request) -> Any:
        """预警待办。"""
        return templates.TemplateResponse(request, "warnings.html", _ctx(request))

    @router.get("/diagnosis/{diagnosis_id}", response_class=HTMLResponse, name="diagnosis_detail")
    async def diagnosis_detail_page(request: Request, diagnosis_id: str) -> Any:
        """诊断详情。"""
        return templates.TemplateResponse(
            request,
            "diagnosis_detail.html",
            _ctx(request, {"diagnosis_id": diagnosis_id}),
        )

    @router.get("/analysis", response_class=HTMLResponse, name="analysis")
    async def analysis_page(request: Request) -> Any:
        """分析与节能。"""
        return templates.TemplateResponse(request, "analysis.html", _ctx(request))

    @router.get("/knowledge", response_class=HTMLResponse, name="knowledge")
    async def knowledge_page(request: Request) -> Any:
        """知识库检索（只读引用，不作为操作指令）。"""
        return templates.TemplateResponse(request, "knowledge.html", _ctx(request))

    @router.get("/reports", response_class=HTMLResponse, name="reports")
    async def reports_page(request: Request) -> Any:
        """报告。"""
        return templates.TemplateResponse(request, "reports.html", _ctx(request))

    @router.get("/settings", response_class=HTMLResponse, name="settings")
    async def settings_page(request: Request) -> Any:
        """设置。"""
        return templates.TemplateResponse(request, "settings.html", _ctx(request))

    @router.get("/self-check", response_class=HTMLResponse, name="self_check")
    async def self_check_page(request: Request) -> Any:
        """自检与平台信息。"""
        return templates.TemplateResponse(request, "self_check.html", _ctx(request))

    @router.get("/wallboard", response_class=HTMLResponse, name="wallboard")
    async def wallboard_page(request: Request) -> Any:
        """大屏全局监视（只读、轮播、断线提示）。"""
        return templates.TemplateResponse(request, "wallboard.html", _ctx(request))

    _LOGGER.debug("页面路由已注册：12 个页面")
    return router, templates
