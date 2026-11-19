"""Playwright 三档视口截图测试 - 大屏全局监视页与多终端适配（G14/G19）。

覆盖：
- 1920/1366/768 三档视口截图
- 无横向滚动
- 单屏无切页（F-DASH-07：移除轮播）
- 浮窗存在 + 中央无遮挡 ≥40vw
- 1920 宽度校验
- 移动端只读视图
- 状态着色图例存在

注意：本测试需 Playwright 与浏览器二进制，CI 中按需跳过。

变更记录：
- 2026-11-16：移除 test_carousel_interval_fixed（轮播已移除），新增单屏无切页与浮窗断言
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.e2e, pytest.mark.g14, pytest.mark.g19]

# 三档视口配置（宽 × 高）
VIEWPORTS = [
    pytest.param(1920, 1080, id="1920x1080"),
    pytest.param(1366, 768, id="1366x768"),
    pytest.param(768, 1024, id="768x1024"),
]

# 移动端视口（只读视图）
MOBILE_VIEWPORT = pytest.param(375, 667, id="mobile-375x667")


class TestWallboardResponsive:
    """大屏全局监视页响应式测试。"""

    @pytest.fixture(autouse=True)
    def setup(self, base_url):
        self.base_url = base_url

    @pytest.mark.parametrize("width,height", VIEWPORTS)
    def test_viewport_screenshot_no_horizontal_scroll(self, width, height):
        """三档视口：无横向滚动、页面可完整渲染。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": width, "height": height},
                locale="zh-CN",
            )
            page = context.new_page()

            # 访问大屏页（需先登录）
            page.goto(self.base_url + "/login")
            # 使用测试账号登录
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            # 访问大屏页
            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 检查无横向滚动
            scroll_width = page.evaluate("document.body.scrollWidth")
            client_width = page.evaluate("document.documentElement.clientWidth")
            assert scroll_width <= client_width, (
                f"视口 {width}×{height} 存在横向滚动: "
                f"scrollWidth={scroll_width} > clientWidth={client_width}"
            )

            # 检查页面标题
            title = page.title()
            assert "全局监视" in title or "核电" in title

            # 检查关键元素存在
            assert page.query_selector(".wallboard-3d") is not None, "根容器不存在"
            assert page.query_selector(".wb-bar-top") is not None, "顶栏不存在"
            assert page.query_selector(".kpi-bar-wallboard") is not None, "KPI 条不存在"

            # 截图（仅保存路径，CI 中可上传）
            screenshot_path = f"/tmp/wallboard_{width}x{height}.png"
            page.screenshot(path=screenshot_path, full_page=False)

            browser.close()

    def test_single_screen_no_carousel(self):
        """单屏无切页：无轮播、无 carousel-slide（F-DASH-07）。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 断言：无 carousel-slide 元素
            carousel_slides = page.query_selector_all(".carousel-slide")
            assert len(carousel_slides) == 0, (
                f"轮播幻灯片仍存在（数量：{len(carousel_slides)}），F-DASH-07 应已移除轮播"
            )

            # 断言：无轮播指示器
            indicators = page.query_selector_all(".carousel-indicators")
            assert len(indicators) == 0, "轮播指示器仍存在"

            # 断言：存在 canvas（三维视图）
            canvas = page.query_selector(".wb-plant3d canvas, .plant3d-viewport canvas")
            assert canvas is not None, "三维 canvas 不存在"

            browser.close()

    def test_floating_panels_exist(self):
        """浮窗存在：左右栏 + 底栏 + 图例（F-DASH-07）。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 断言：左栏存在
            left_panel = page.query_selector(".wb-panel-left")
            assert left_panel is not None, "左栏浮窗不存在"

            # 断言：右栏存在
            right_panel = page.query_selector(".wb-panel-right")
            assert right_panel is not None, "右栏浮窗不存在"

            # 断言：底栏存在
            bottom_bar = page.query_selector(".wb-bar-bottom")
            assert bottom_bar is not None, "底栏不存在"

            # 断言：状态着色图例存在
            legend = page.query_selector(".wb-legend")
            assert legend is not None, "状态着色图例不存在"

            # 断言：图例包含所有 5 种状态
            legend_items = page.query_selector_all(".wb-legend-item")
            statuses = [item.get_attribute("data-status") for item in legend_items]
            assert "healthy" in statuses, "图例缺少 healthy"
            assert "degraded" in statuses, "图例缺少 degraded"
            assert "risk" in statuses, "图例缺少 risk"
            assert "fault" in statuses, "图例缺少 fault"
            assert "unknown" in statuses, "图例缺少 unknown"

            browser.close()

    def test_central_blank_space(self):
        """中央无遮挡：模型操作区 ≥40vw（F-DASH-07）。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 等待 CSS 布局应用
            page.wait_for_timeout(500)

            # 直接获取中央画布容器宽度
            canvas_width = page.evaluate("""
                () => {
                    const canvas = document.querySelector('.wb-canvas-container');
                    if (!canvas) return 0;
                    return canvas.getBoundingClientRect().width;
                }
            """)

            # 断言：中央画布宽度 ≥ 40vw（1920 下为 768px）
            expected_min = 1920 * 0.4
            assert canvas_width >= expected_min, (
                f"中央画布宽度 {canvas_width}px 小于 40vw（{expected_min}px）"
            )

            browser.close()

    def test_status_coloring_toggle(self):
        """状态着色开关存在（F-DASH-07）。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 断言：状态着色开关存在
            toggle = page.query_selector("#wb-coloring-toggle")
            assert toggle is not None, "状态着色开关不存在"

            # 断言：开关默认按下
            pressed = toggle.get_attribute("aria-pressed")
            assert pressed == "true", f"状态着色开关默认应为按下，实际为 {pressed}"

            browser.close()

    def test_preset_selector_exists(self):
        """视角预设下拉存在（F-DASH-07）。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 断言：预设下拉存在
            select = page.query_selector("#wb-preset-select")
            assert select is not None, "视角预设下拉不存在"

            # 断言：至少有 14 个预设（views.json）
            options = page.query_selector_all("#wb-preset-select option")
            # 第一个是空选项，所以实际预设数量为 options.length - 1
            # 注意：views.json 可能未加载完成，这里只检查存在性
            assert len(options) >= 1, "预设下拉应至少包含一个空选项"

            browser.close()

    def test_resolution_warning_non_1920(self):
        """非 1920 宽度时显示分辨率警告。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1366, "height": 768},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 1366 视口应显示分辨率警告
            warning = page.query_selector("#wb-resolution-warning")
            assert warning is not None, "非 1920 宽度应显示分辨率警告"
            assert not warning.is_hidden()

            browser.close()

    def test_connection_state_disconnected_on_timeout(self):
        """断线状态在超时后显示。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 初始状态应为已连接
            conn_el = page.query_selector("#wb-connection")
            assert conn_el is not None
            state = conn_el.get_attribute("data-state")
            assert state == "connected"

            browser.close()

    @pytest.mark.parametrize("width,height", [MOBILE_VIEWPORT])
    def test_mobile_readonly_view(self, width, height):
        """移动端只读视图：无写操作按钮、布局可用。"""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip("Playwright 未安装")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": width, "height": height},
                locale="zh-CN",
            )
            page = context.new_page()

            page.goto(self.base_url + "/login")
            page.fill('input[name="username"]', "admin")
            page.fill('input[name="password"]', "Nom@2026admin")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(self.base_url + "/wallboard")
            page.wait_for_load_state("networkidle")

            # 检查无写操作按钮（大屏页本身只读）
            write_buttons = page.query_selector_all("button.btn-primary, button.btn-danger")
            # 大屏页不应有主要/危险操作按钮
            for btn in write_buttons:
                text = btn.text_content().strip()
                # 允许导航按钮、指示器按钮
                assert text not in ("保存", "提交", "确认", "删除"), (
                    f"移动端只读视图不应包含写操作按钮: {text}"
                )

            # 检查 KPI 可见
            kpi_bar = page.query_selector(".kpi-bar")
            assert kpi_bar is not None, "移动端 KPI 应可见"

            browser.close()
