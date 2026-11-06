"""页面层：Jinja2 模板与静态产物（不含 Python 业务逻辑）。

本模块定义 10 个页面的注册表（与附录 B.1 一致）。
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "Page",
    "PAGES",
]


@dataclass(frozen=True, slots=True)
class Page:
    """页面注册项（不可变）。"""

    route: str
    name: str
    icon: str
    requires_auth: bool
    template: str


# 10 个页面注册表（与附录 B.1 一致）
PAGES: tuple[Page, ...] = (
    Page(route="/login", name="登录", icon="login", requires_auth=False, template="login.html"),
    Page(route="/dashboard", name="首页态势", icon="dashboard", requires_auth=True, template="dashboard.html"),
    Page(route="/equipment", name="设备台账", icon="equipment", requires_auth=True, template="equipment.html"),
    Page(route="/equipment/{id}", name="设备360", icon="equipment-detail", requires_auth=True, template="equipment_detail.html"),
    Page(route="/warnings", name="预警待办", icon="warning", requires_auth=True, template="warnings.html"),
    Page(route="/diagnosis/{id}", name="诊断详情", icon="diagnosis", requires_auth=True, template="diagnosis_detail.html"),
    Page(route="/analysis", name="分析与节能", icon="analysis", requires_auth=True, template="analysis.html"),
    Page(route="/reports", name="报告", icon="report", requires_auth=True, template="reports.html"),
    Page(route="/settings", name="设置", icon="settings", requires_auth=True, template="settings.html"),
    Page(route="/self-check", name="自检", icon="check", requires_auth=True, template="self_check.html"),
)