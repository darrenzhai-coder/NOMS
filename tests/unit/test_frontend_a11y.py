"""前端交互与可访问性回归测试（UI 重构阶段 2B）。

覆盖：

* B1 弹窗焦点管理：role/aria-modal/aria-labelledby、Tab 陷阱、Esc、焦点归还、背景 inert；
* B2 用户菜单键盘可达：原生 button、aria-expanded 同步、全局 focus-within；
* B3 Toast 读屏播报：status/polite，错误态 alert；
* B4 表格密度与语义：th scope、吸顶表头、等宽数字、当前页高亮。

本文件只读取静态文本与 CSS/JS，不启动服务、不访问数据库。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
CSS = ROOT / "static" / "css"
JS = ROOT / "static" / "js"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_dialogs_expose_modal_semantics() -> None:
    """弹窗必须有 dialog 语义，并通过标题建立可读名称（B1）。"""
    dialogs = (
        ("warnings.html", "handle-dialog-title"),
        ("reports.html", "report-title"),
    )
    for name, title_id in dialogs:
        text = _read(TEMPLATES / name)
        assert 'role="dialog"' in text, f"{name} 缺少 role=dialog"
        assert 'aria-modal="true"' in text, f"{name} 缺少 aria-modal"
        assert f'aria-labelledby="{title_id}"' in text, f"{name} 未关联标题"
        assert f'id="{title_id}"' in text, f"{name} 缺少标题 id"
        assert re.search(
            rf'id="{title_id}"[^>]*tabindex="-1"', text
        ), f"{name} 标题不可编程聚焦，打开时无法移入焦点"


def test_dialogs_trap_focus_and_return_it() -> None:
    """Tab 循环、Esc/遮罩关闭、焦点归还与背景 inert（B1）。"""
    for name in ("warnings.html", "reports.html"):
        text = _read(TEMPLATES / name)
        assert "event.key === 'Escape'" in text, f"{name} 缺少 Esc 关闭"
        assert "event.key !== 'Tab'" in text, f"{name} 缺少 Tab 焦点陷阱"
        assert "setBackgroundInert" in text, f"{name} 未处理背景不可聚焦"
        assert "inert" in text, f"{name} 未使用 inert"
        assert "lastFocusedElement" in text, f"{name} 未记录触发元素"
        assert re.search(r"lastFocusedElement\.focus\(\)", text), f"{name} 未归还焦点"
        assert "onclick=" not in text, f"{name} 出现内联 onclick"


def test_user_menu_is_keyboard_reachable() -> None:
    """用户菜单改为原生 button，并保留退出登录表单与 CSRF（B2）。"""
    navbar = _read(TEMPLATES / "partials" / "navbar.html")
    assert 'class="user-menu-trigger"' in navbar, "缺少用户菜单触发按钮"
    assert re.search(r"<button[^>]*type=\"button\"", navbar), "触发元素不是原生 button"
    assert 'aria-expanded="false"' in navbar, "缺少初始 aria-expanded"
    assert 'aria-controls="user-dropdown"' in navbar, "缺少 aria-controls"
    assert 'id="user-dropdown"' in navbar, "下拉缺少 id"
    assert 'action="/api/auth/logout"' in navbar, "退出登录表单被移除"
    assert 'name="csrf_token"' in navbar, "CSRF token 被移除"

    app = _read(JS / "app.js")
    assert "setAttribute('aria-expanded'" in app, "app.js 未同步 aria-expanded"
    assert "setUserMenu(false)" in app, "app.js 未实现关闭逻辑"


def test_user_menu_has_single_visual_open_source() -> None:
    """菜单展开只由 is-open 驱动，避免视觉与 aria-expanded 脱节（B2 / M2）。

    CSS 的 :focus-within 或 :hover 会让下拉在 aria-expanded="false" 时也展开，
    读屏用户会听到"已折叠"而画面已展开，因此不允许存在隐式展开规则。
    """
    layout = _read(CSS / "layout.css")
    assert ".user-menu.is-open .user-dropdown" in layout, "缺少点击展开规则"
    assert ":focus-within .user-dropdown" not in layout, "focus-within 会绕过 aria-expanded"
    assert "data-force-closed" not in layout, "focus-within 抑制规则应随隐式展开一并移除"

    navbar = _read(TEMPLATES / "partials" / "navbar.html")
    assert ".user-menu:hover .user-dropdown" not in navbar, "hover 会绕过 aria-expanded"

    app = _read(JS / "app.js")
    assert "data-force-closed" not in app, "app.js 仍残留已废弃的抑制标记"


def test_dropdown_link_closes_menu() -> None:
    """下拉内链接点击后收起，SPA 跳转不会留下展开态（B2 / M3）。"""
    app = _read(JS / "app.js")
    assert re.search(
        r"userMenu\.addEventListener\('click'.*?closest\('a\[href\]'\).*?setUserMenu\(false\)",
        app,
        re.S,
    ), "下拉内链接点击未收起菜单"


def test_spa_page_switch_cleans_up_dialog_state() -> None:
    """SPA 切页必须释放 inert 与 document 级监听（B1 / M1）。"""
    app = _read(JS / "app.js")

    # 调用点必须落在 loadPage 前部，而不是仅有方法定义
    load_page = re.search(r"async loadPage\(route\)\s*\{(.{0,400})", app, re.S)
    assert load_page, "未找到 loadPage 方法"
    assert "_cleanupPageState()" in load_page.group(1), (
        "loadPage 起始处未调用清理方法（仅有定义不算）"
    )
    assert "_cleanupPageState() {" in app, "清理方法未实现"
    assert 'querySelectorAll(\'[data-dialog-inert]\')' in app, (
        "清理方法缺少 inert 兜底清扫"
    )

    # 模板必须提供清理钩子，并真正移除 keydown 监听
    for name in ("warnings.html", "reports.html"):
        text = _read(TEMPLATES / name)
        assert "window.__nomCleanupDialogs" in text, f"{name} 缺少弹窗清理钩子"
        assert re.search(
            r"__nomCleanupDialogs[\s\S]{0,600}?removeEventListener\('keydown'",
            text,
        ), f"{name} 清理钩子未移除 keydown 监听"


def test_every_modal_page_registers_cleanup_hook() -> None:
    """含 aria-modal 的模板必须登记清理钩子，防止新增弹窗页面回归 M1（S6）。"""
    modal_pages = [
        path for path in TEMPLATES.rglob("*.html")
        if 'aria-modal="true"' in _read(path)
    ]
    assert modal_pages, "未找到任何模态弹窗模板，测试前提失效"
    for path in modal_pages:
        assert "window.__nomCleanupDialogs" in _read(path), (
            f"{path.name} 含模态弹窗但未实现 window.__nomCleanupDialogs 契约"
        )


def test_toast_announces_to_screen_readers() -> None:
    """每条 toast 自成一个 live region，容器不再声明（B3 / M4）。

    容器声明 role="status" 时，错误子项再加 role="alert" 会形成嵌套 live
    region，同一条消息可能被朗读两次。改为容器只做布局、由每条 toast
    按类型声明 role。
    """
    base = _read(TEMPLATES / "base.html")
    assert 'id="toast-container"' in base
    assert re.search(r'<div id="toast-container"[^>]*>', base), "Toast 容器被破坏"

    container_tag = re.search(r'<div id="toast-container"[^>]*>', base).group(0)
    assert "aria-live" not in container_tag, "容器不应再声明 aria-live"
    assert "role=" not in container_tag, "容器不应再声明 role，避免与子项嵌套"

    request = _read(JS / "request.js")
    assert "setAttribute('role', type === 'error' ? 'alert' : 'status')" in request, (
        "toast 未按类型声明独立 live region"
    )
    assert "setAttribute('aria-live'" not in request, (
        "toast 不应显式设置 aria-live（role 已隐含）"
    )
    # 先插入空节点、后填文本，保证读屏能捕获内容变更
    assert request.index("container.appendChild(toast)") < request.index(
        "toast.textContent = message"
    ), "文本必须在插入容器之后写入"



def test_table_headers_are_scoped() -> None:
    """四个表格页的全部 th 必须声明 scope=col（B4）。"""
    for name in ("equipment.html", "warnings.html", "reports.html", "equipment_detail.html"):
        text = _read(TEMPLATES / name)
        headers = re.findall(r"<th[\s>][^>]*>", text)
        assert headers, f"{name} 未找到表头"
        for header in headers:
            assert 'scope="col"' in header, f"{name} 表头缺少 scope: {header}"


def test_table_density_sticky_header_and_numeric_alignment() -> None:
    """表格内边距、吸顶表头、等宽数字与当前页高亮（B4）。"""
    components = _read(CSS / "components.css")

    assert re.search(
        r"th,\s*td\s*\{[^}]*padding:\s*0\.5rem\s+0\.75rem", components, re.S
    ), "表格单元格内边距未调整为 0.5rem 0.75rem"
    assert re.search(
        r"thead th\s*\{[^}]*position:\s*sticky", components, re.S
    ), "表头缺少 sticky 定位"
    assert re.search(r"thead th\s*\{[^}]*top:\s*0", components, re.S), "表头缺少 top: 0"
    assert "font-variant-numeric: tabular-nums" in components, "缺少等宽数字规则"
    assert ".current-page" in components, "缺少当前页样式"
    assert re.search(
        r"\.current-page\s*\{[^}]*background-color:\s*var\(--color-primary\)", components, re.S
    ), "当前页未使用主色高亮"

    for name in ("equipment.html", "warnings.html", "reports.html", "equipment_detail.html"):
        assert 'class="num"' in _read(TEMPLATES / name), f"{name} 数值列未标记 num"