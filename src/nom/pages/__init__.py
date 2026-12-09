"""页面层：Jinja2 模板与静态产物（不含 Python 业务逻辑）。

本模块定义页面注册表 ``PAGES``（与附录 B.1 一致），并派生左侧导航。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = [
    "NAV_EXCLUDED_ROUTES",
    "NAV_ICONS",
    "PAGES",
    "Page",
    "build_nav_pages",
]


@dataclass(frozen=True, slots=True)
class Page:
    """页面注册项（不可变）。"""

    route: str
    name: str
    icon: str
    requires_auth: bool
    template: str
    group: str = "监控"


# 12 个页面注册表（与附录 B.1 一致，含大屏全局监视页、知识库检索页）
# group 仅用于左侧导航分组渲染（P1-4）：监控 / 分析 / 处置 / 配置
PAGES: tuple[Page, ...] = (
    Page(route="/login", name="登录", icon="login", requires_auth=False, template="login.html"),
    Page(route="/dashboard", name="首页态势", icon="dashboard", requires_auth=True, template="dashboard.html", group="监控"),
    Page(route="/equipment", name="设备台账", icon="equipment", requires_auth=True, template="equipment.html", group="监控"),
    Page(route="/equipment/{equipment_id}", name="设备360", icon="equipment-detail", requires_auth=True, template="equipment_detail.html", group="监控"),
    Page(route="/warnings", name="预警待办", icon="warning", requires_auth=True, template="warnings.html", group="监控"),
    Page(route="/wallboard", name="大屏监视", icon="wallboard", requires_auth=True, template="wallboard.html", group="监控"),
    Page(route="/diagnosis/{diagnosis_id}", name="诊断详情", icon="diagnosis", requires_auth=True, template="diagnosis_detail.html", group="分析"),
    Page(route="/analysis", name="分析与节能", icon="analysis", requires_auth=True, template="analysis.html", group="分析"),
    Page(route="/knowledge", name="知识库", icon="knowledge", requires_auth=True, template="knowledge.html", group="分析"),
    Page(route="/reports", name="报告", icon="report", requires_auth=True, template="reports.html", group="处置"),
    Page(route="/settings", name="设置", icon="settings", requires_auth=True, template="settings.html", group="配置"),
    Page(route="/self-check", name="自检", icon="check", requires_auth=True, template="self_check.html", group="配置"),
)
# 左侧导航图标（emoji 仅用于展示层，与业务语义解耦）。
# 未列出的图标回退为中性符号，避免新增页面因缺少映射而无法渲染。
NAV_ICONS: dict[str, str] = {
    "login": "🔑",
    "dashboard": "📊",
    "equipment": "⚙️",
    "equipment-detail": "⚙️",
    "warning": "⚠️",
    "diagnosis": "🩺",
    "analysis": "📈",
    "knowledge": "📚",
    "report": "📄",
    "settings": "🔒",
    "check": "✅",
    "wallboard": "🖥️",
}

# 不进入左侧主导航的路由：
# - /login：认证页；
# - /settings：入口在头像用户菜单（前端约定）；
# - 两个动态详情页：由列表页跳转，不设固定导航。
NAV_EXCLUDED_ROUTES: frozenset[str] = frozenset(
    {
        "/login",
        "/settings",
        "/equipment/{equipment_id}",
        "/diagnosis/{diagnosis_id}",
    }
)


def build_nav_pages() -> tuple[dict[str, Any], ...]:
    """从 ``PAGES`` 派生左侧导航项（导航唯一数据源 = PAGES）。

    返回不可变的元组，元素结构与模板 ``partials/navbar.html`` 期望一致：
    ``route`` / ``icon`` / ``icon_id`` / ``name`` / ``requires_auth``。
    ``icon`` 为 emoji（兼容旧模板），``icon_id`` 为 SVG sprite 的 symbol 名（P1-1）。
    """
    return tuple(
        {
            "route": page.route,
            "icon": NAV_ICONS.get(page.icon, "•"),
            "icon_id": page.icon,
            "name": page.name,
            "group": page.group,
            "requires_auth": page.requires_auth,
        }
        for page in PAGES
        if page.route not in NAV_EXCLUDED_ROUTES
    )