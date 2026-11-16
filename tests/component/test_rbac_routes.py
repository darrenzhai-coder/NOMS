"""RBAC 越权用例：角色 × 代表性受保护路由（F-SYS-07、AC-SYS-05）。

覆盖未认证 401/302、viewer/operator/admin/未知角色的 200/403 断言。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD, AppEnv

pytestmark = pytest.mark.component


def _login(env: AppEnv, username: str) -> TestClient:
    """登录并返回携带会话 Cookie 的客户端。"""
    client = TestClient(env.app)
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return client


# ---------------------------------------------------------------------------
# 未认证
# ---------------------------------------------------------------------------


def test_unauthenticated_api_returns_401(auth_env: AppEnv) -> None:
    client = TestClient(auth_env.app)
    assert client.get("/api/warnings").status_code == 401
    assert client.get("/api/self-check").status_code == 401


def test_unauthenticated_page_redirects_to_login(auth_env: AppEnv) -> None:
    client = TestClient(auth_env.app)
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"].startswith("/login")


def test_exempt_routes_are_anonymous(auth_env: AppEnv) -> None:
    client = TestClient(auth_env.app)
    assert client.get("/api/health").status_code in (200, 503)
    assert client.get("/metrics").status_code == 200
    assert client.get("/login").status_code == 200


def test_unknown_page_still_returns_404(auth_env: AppEnv) -> None:
    """未登记路径不被 RBAC 拦截，交给路由返回 404。"""
    client = TestClient(auth_env.app)
    assert client.get("/nonexistent-page-12345").status_code == 404


# ---------------------------------------------------------------------------
# viewer：只读
# ---------------------------------------------------------------------------


def test_viewer_can_read_pages_and_data(auth_env: AppEnv) -> None:
    client = _login(auth_env, "viewer")
    assert client.get("/dashboard").status_code == 200
    assert client.get("/warnings").status_code == 200
    assert client.get("/api/warnings").status_code == 200
    assert client.get("/api/dashboard/overview").status_code == 200
    assert client.get("/api/auth/session").status_code == 200


def test_viewer_cannot_read_self_check(auth_env: AppEnv) -> None:
    """Q-10 最小权限默认：viewer 不获得自检读取权限。"""
    client = _login(auth_env, "viewer")
    assert client.get("/self-check").status_code == 403
    assert client.get("/api/self-check").status_code == 403


def test_viewer_cannot_write(auth_env: AppEnv) -> None:
    client = _login(auth_env, "viewer")
    assert client.post("/api/warnings/W1/ack", params={"by": "viewer"}).status_code == 403
    assert client.post("/api/rules/reload").status_code == 403
    assert client.post("/api/perf/freeze").status_code == 403


# ---------------------------------------------------------------------------
# operator：只读 + 运维动作 + 自检只读
# ---------------------------------------------------------------------------


def test_operator_can_read_self_check(auth_env: AppEnv) -> None:
    """Q-10 安全默认：运维员只读可访问自检与平台信息。"""
    client = _login(auth_env, "operator")
    assert client.get("/self-check").status_code == 200
    assert client.get("/api/self-check").status_code == 200


def test_operator_can_ack_warning_but_not_admin_ops(auth_env: AppEnv) -> None:
    client = _login(auth_env, "operator")
    # 预警写权限通过；记录不存在时业务层返回 404 信封，但绝不是 403。
    assert client.post("/api/warnings/W1/ack", params={"by": "operator"}).status_code != 403
    assert client.post("/api/rules/reload").status_code == 403
    assert client.post("/api/perf/freeze").status_code == 403


# ---------------------------------------------------------------------------
# admin：全部权限
# ---------------------------------------------------------------------------


def test_admin_can_access_all_representative_routes(auth_env: AppEnv) -> None:
    client = _login(auth_env, "admin")
    assert client.get("/dashboard").status_code == 200
    assert client.get("/self-check").status_code == 200
    assert client.get("/api/self-check").status_code == 200
    assert client.get("/api/warnings").status_code == 200
    assert client.post("/api/warnings/W1/ack", params={"by": "admin"}).status_code != 403


def test_admin_passes_rbac_for_admin_ops(auth_env: AppEnv) -> None:
    """权限校验通过后，路由未挂载导致的 404 不属于 RBAC 拒绝。"""
    client = _login(auth_env, "admin")
    assert client.post("/api/rules/reload").status_code != 403
    assert client.post("/api/perf/freeze").status_code != 403


# ---------------------------------------------------------------------------
# 未知角色：仅自身会话
# ---------------------------------------------------------------------------


def test_unknown_role_has_only_self_service(auth_env: AppEnv) -> None:
    client = _login(auth_env, "auditor")
    assert client.get("/api/auth/session").status_code == 200
    assert client.get("/api/warnings").status_code == 403
    assert client.get("/dashboard").status_code == 403
