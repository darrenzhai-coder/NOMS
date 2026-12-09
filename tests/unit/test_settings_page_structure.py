"""设置页导航与「关于」栏结构回归。

覆盖本次 UI 调整（复用既有页面与 F 编号，不新增页面）：

* 「设置」从全局侧边栏移入左下角用户菜单，与「个人信息」并列；
* 设置页提供二级分组锚点导航，分组必须与真实内容一致；
* 关于栏字段齐全，免责声明与页脚同源（C-SCOPE-01）；
* 进程运行时间未注入时回退为 0，不推断运行状态。

本文件只读取静态文本与纯函数，不启动服务、不访问数据库、不加载模型。
"""

from __future__ import annotations

import time
from pathlib import Path

from nom.api.routes.pages import _NAV_PAGES, _SETTINGS_SECTIONS, _uptime_seconds
from nom.pages import PAGES

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"


def _read(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def test_sidebar_no_longer_contains_settings() -> None:
    routes = [page["route"] for page in _NAV_PAGES]
    assert "/settings" not in routes
    assert "/dashboard" in routes
    assert "/self-check" in routes


def test_settings_page_is_still_registered() -> None:
    routes = [page.route for page in PAGES]
    assert "/settings" in routes
    # 本次调整不改变附录 B.1 的 10 页清单；PAGES 另含 /login 与 /knowledge 共 12 项
    assert len(PAGES) == 12
    assert "/knowledge" in routes


def test_user_menu_holds_settings_entry() -> None:
    navbar = _read("partials/navbar.html")
    assert 'href="/settings#personal"' in navbar
    assert 'href="/settings"' in navbar
    # 原 /settings/password 为无路由死链，已并入设置页「安全」分组
    assert "/settings/password" not in navbar


def test_settings_sections_match_template_ids() -> None:
    settings_html = _read("settings.html")
    for section in _SETTINGS_SECTIONS:
        anchor = section["anchor"]
        assert f'id="{anchor}"' in settings_html
    assert 'data-anchor="{{ section.anchor }}"' in settings_html
    assert 'aria-label="设置分组"' in settings_html
    assert "aria-current" in settings_html
    # 分组不得包含未落地的空壳内容
    assert [section["anchor"] for section in _SETTINGS_SECTIONS] == [
        "personal",
        "security",
        "notification",
        "display",
        "about",
    ]


def test_about_section_has_required_fields() -> None:
    settings_html = _read("settings.html")
    for label in (
        "系统名称",
        "版本",
        "系统简介",
        "技术栈",
        "运行环境",
        "免责声明",
        "已运行时间",
    ):
        assert f"<dt>{label}</dt>" in settings_html
    assert 'id="uptime-display"' in settings_html
    assert "data-uptime=" in settings_html


def test_disclaimer_matches_footer() -> None:
    disclaimer = (
        "本平台仅供参考，诊断结论不作为生产控制指令。如需操作，请按正式规程并经值长/运行人员确认。"
    )
    assert disclaimer in _read("settings.html")
    assert disclaimer in _read("base.html")


def test_uptime_helper_does_not_infer_state() -> None:
    assert _uptime_seconds(None) == 0
    assert _uptime_seconds(time.monotonic() - 10) >= 9
