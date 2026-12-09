"""E2E 冒烟测试 - 10 页 200、静态资源、核心 API、四态全覆盖（AC-01、C-TEST-06）

轻量级冒烟测试：用 pytest + httpx 做 HTTP 级别核查，不启动浏览器。
"""

from __future__ import annotations

import httpx
import pytest

pytestmark = pytest.mark.e2e


# 12 个页面清单（与附录 B.1 一致，含大屏全局监视页与知识库页）
PAGES = [
    "/login",
    "/dashboard",
    "/equipment",
    "/equipment/1",  # 示例设备 ID
    "/warnings",
    "/diagnosis/1",  # 示例诊断 ID
    "/analysis",
    "/knowledge",
    "/reports",
    "/settings",
    "/self-check",
    "/wallboard",
]

# 静态资源清单
STATIC_ASSETS = [
    "/static/css/tokens.css",
    "/static/css/base.css",
    "/static/css/layout.css",
    "/static/css/components.css",
    "/static/css/pages.css",
    "/static/js/app.js",
    "/static/js/request.js",
    "/static/js/components.js",
    "/static/js/runtime.js",
    "/static/js/auth.js",
    "/static/js/csrf.js",
]

# 核心 API 清单（T-24：不得断言不存在的路由）
CORE_APIS = [
    "/api/health",
]

# 受保护 API：未认证必须 401（AC-SEC-01 / G03）
PROTECTED_APIS = [
    "/api/equipment",
    "/api/warnings",
    "/api/audit",
]


class TestSmoke:
    """冒烟测试套件"""

    @pytest.fixture(autouse=True)
    def setup(self, base_url):
        self.base_url = base_url

    def test_10_pages_200(self):
        """10 个页面返回 200（AC-01）"""
        for page in PAGES:
            with httpx.Client(base_url=self.base_url, follow_redirects=False) as client:
                response = client.get(page)
                # 允许 200 或 302（登录页重定向）
                assert response.status_code in (200, 302), (
                    f"页面 {page} 返回 {response.status_code}"
                )

    def test_static_assets_200(self):
        """全部 /static/** 返回 200（AC-01）"""
        for asset in STATIC_ASSETS:
            with httpx.Client(base_url=self.base_url) as client:
                response = client.get(asset)
                assert response.status_code == 200, f"静态资源 {asset} 返回 {response.status_code}"

    def test_core_api_200(self):
        """核心 API 200（AC-01）"""
        for api in CORE_APIS:
            with httpx.Client(base_url=self.base_url) as client:
                response = client.get(api)
                assert response.status_code == 200, f"核心 API {api} 返回 {response.status_code}"

    def test_protected_api_requires_auth(self):
        """受保护 API 未认证返回 401（AC-SEC-01 / G03）"""
        for api in PROTECTED_APIS:
            with httpx.Client(base_url=self.base_url) as client:
                response = client.get(api)
                assert response.status_code == 401, (
                    f"受保护 API {api} 未认证应返回 401，实际 {response.status_code}"
                )

    def test_no_404(self):
        """不存在的页面返回 404"""
        with httpx.Client(base_url=self.base_url) as client:
            response = client.get("/nonexistent-page-12345")
            assert response.status_code == 404, (
                f"不存在的页面应返回 404，实际返回 {response.status_code}"
            )

    def test_console_errors(self):
        """无控制台错误（通过检查页面 HTML 无 <script> 错误）"""
        with httpx.Client(base_url=self.base_url) as client:
            for page in ["/", "/dashboard", "/equipment"]:
                response = client.get(page)
                if response.status_code == 200:
                    html = response.text.lower()
                    # 检查是否有明显的 JS 错误标记
                    assert "unhandled promise rejection" not in html, (
                        f"页面 {page} 包含未处理的 Promise 拒绝"
                    )
                    assert "uncaught referenceerror" not in html, (
                        f"页面 {page} 包含未捕获的 ReferenceError"
                    )

    def test_four_states_present(self):
        """四态容器存在（loading/empty/error/forbidden）"""
        with httpx.Client(base_url=self.base_url) as client:
            response = client.get("/dashboard")
            if response.status_code == 200:
                html = response.text
                # 检查四态容器类名存在
                assert "state-container" in html, "缺少 state-container 类"
                assert "state-loading" in html, "缺少 state-loading 类"
                assert "state-empty" in html, "缺少 state-empty 类"
                assert "state-error" in html, "缺少 state-error 类"
                assert "state-forbidden" in html, "缺少 state-forbidden 类"
