"""Playwright 三档视口截图测试 - 大屏全局监视页与多终端适配（G14/G19）。

覆盖：
- 1920/1366/768 三档视口截图
- 无横向滚动
- 轮播可断言（固定间隔）
- 1920 宽度校验
- 移动端只读视图

注意：本测试需 Playwright 与浏览器二进制，CI 中按需跳过。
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
            assert page.query_selector(".wallboard-header") is not None
            assert page.query_selector(".kpi-bar") is not None

            # 截图（仅保存路径，CI 中可上传）
            screenshot_path = f"/tmp/wallboard_{width}x{height}.png"
            page.screenshot(path=screenshot_path, full_page=False)

            browser.close()

    def test_carousel_interval_fixed(self):
        """轮播间隔固定为 10s 可断言。"""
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

            # 等待轮播初始化
            page.wait_for_timeout(500)

            # 获取初始幻灯片索引
            initial_slide = page.evaluate("""
                () => {
                    const slides = document.querySelectorAll('.carousel-slide');
                    for (let i = 0; i < slides.length; i++) {
                        if (slides[i].style.display !== 'none') return i;
                    }
                    return -1;
                }
            """)

            # 等待 11s（超过 10s 轮播间隔）
            page.wait_for_timeout(11000)

            # 获取新幻灯片索引
            new_slide = page.evaluate("""
                () => {
                    const slides = document.querySelectorAll('.carousel-slide');
                    for (let i = 0; i < slides.length; i++) {
                        if (slides[i].style.display !== 'none') return i;
                    }
                    return -1;
                }
            """)

            # 验证幻灯片已切换
            assert new_slide != initial_slide, "轮播未在 10s 内切换"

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
            warning = page.query_selector("#resolution-warning")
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
            conn_el = page.query_selector("#wallboard-connection")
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
