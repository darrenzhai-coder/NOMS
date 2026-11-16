"""用户生命周期与会话失效组件测试（G04、F-SYS-08、AC-SYS-06）。

判据：创建 → 登录 → 禁用 → 旧会话 401 → 再登录 403 → 启用后可登录；
管理员/非管理员越权；改密/重置后旧会话失效；审计留痕。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD, AppEnv

pytestmark = pytest.mark.component

_COOKIE = "nom_session"
_NEW_PASSWORD = "User@2026pass"


def _login(
    env: AppEnv,
    username: str,
    password: str = PASSWORD,
    *,
    new_password: str | None = None,
) -> TestClient:
    """登录并返回携带会话 Cookie 的客户端；首次登录需同时提供新口令。"""
    client = TestClient(env.app)
    payload: dict[str, str] = {"username": username, "password": password}
    if new_password is not None:
        payload["new_password"] = new_password
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["data"]["user"]["mustChangePassword"] is False, response.text
    return client


def _actions(env: AppEnv) -> list[str]:
    assert env.audit_repository is not None
    return [entry.action for entry in env.audit_repository.list_entries()]


def _create_user(client: TestClient, username: str, role: str = "viewer") -> str:
    response = client.post(
        "/api/users",
        json={"username": username, "role": role, "password": _NEW_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["user"]["id"]


def test_create_login_disable_enable_flow(audit_env: AppEnv) -> None:
    """核心判据：创建→登录→禁用→旧会话 401→再登录 403→启用后可登录。"""
    admin = _login(audit_env, "admin")
    user_id = _create_user(admin, "lifecycle")

    changed = "Lifecycle@2026"
    user = _login(audit_env, "lifecycle", _NEW_PASSWORD, new_password=changed)
    assert user.get("/api/auth/session").status_code == 200

    disabled = admin.put(f"/api/users/{user_id}", json={"disabled": True})
    assert disabled.status_code == 200, disabled.text
    assert user.get("/api/auth/session").status_code == 401

    relogin = TestClient(audit_env.app).post(
        "/api/auth/login",
        json={"username": "lifecycle", "password": _NEW_PASSWORD},
    )
    assert relogin.status_code == 403

    enabled = admin.put(f"/api/users/{user_id}", json={"disabled": False})
    assert enabled.status_code == 200
    again = TestClient(audit_env.app).post(
        "/api/auth/login",
        json={"username": "lifecycle", "password": changed},
    )
    assert again.status_code == 200

    actions = _actions(audit_env)
    assert "user_create" in actions
    assert "user_disable" in actions
    assert "user_enable" in actions
    assert audit_env.audit_repository.verify_chain() is True  # type: ignore[union-attr]


def test_created_user_must_change_password(audit_env: AppEnv) -> None:
    """管理员创建的账号首次登录必须改密。"""
    admin = _login(audit_env, "admin")
    _create_user(admin, "firstchg")
    prompt = TestClient(audit_env.app).post(
        "/api/auth/login",
        json={"username": "firstchg", "password": _NEW_PASSWORD},
    )
    assert prompt.status_code == 200
    assert prompt.json()["data"]["user"]["mustChangePassword"] is True


def test_non_admin_cannot_manage_users(auth_env: AppEnv) -> None:
    """非管理员访问用户管理 API 一律 403。"""
    viewer = _login(auth_env, "viewer")
    assert viewer.get("/api/users").status_code == 403
    assert (
        viewer.post(
            "/api/users",
            json={"username": "x1", "role": "viewer", "password": _NEW_PASSWORD},
        ).status_code
        == 403
    )
    assert viewer.put("/api/users/u-admin", json={"disabled": True}).status_code == 403
    assert viewer.delete("/api/users/u-admin").status_code == 403


def test_viewer_page_hides_admin_sections(auth_env: AppEnv) -> None:
    """设置页对非管理员不渲染管理员分组。"""
    viewer = _login(auth_env, "viewer")
    html = viewer.get("/settings").text
    assert 'id="accounts"' not in html
    assert 'id="audit"' not in html
    assert 'id="platform"' not in html


def test_admin_page_contains_admin_sections(auth_env: AppEnv) -> None:
    """管理员设置页包含账号、审计与平台配置分组。"""
    admin = _login(auth_env, "admin")
    html = admin.get("/settings").text
    for anchor in ("platform", "accounts", "audit"):
        assert f'id="{anchor}"' in html


def test_password_change_invalidates_other_sessions(auth_env: AppEnv) -> None:
    """自助改密后旧会话立即失效，当前会话被刷新为有效。"""
    client = _login(auth_env, "operator")
    old_cookie = client.cookies.get(_COOKIE)
    assert old_cookie
    response = client.put(
        "/api/auth/password",
        json={"old_password": PASSWORD, "new_password": "Changed@2026"},
    )
    assert response.status_code == 200

    stale = TestClient(auth_env.app)
    stale.cookies.set(_COOKIE, old_cookie)
    assert stale.get("/api/auth/session").status_code == 401
    assert client.get("/api/auth/session").status_code == 200


def test_admin_reset_invalidates_target_session(audit_env: AppEnv) -> None:
    """管理员重置口令后目标用户旧会话立即失效，临时口令可登录。"""
    admin = _login(audit_env, "admin")
    user_id = _create_user(admin, "resettarget")
    user = _login(audit_env, "resettarget", _NEW_PASSWORD, new_password="Reset@2026")

    response = admin.post(f"/api/users/{user_id}/reset-password")
    assert response.status_code == 200, response.text
    temporary = response.json()["data"]["temporaryPassword"]
    assert temporary and temporary != _NEW_PASSWORD
    assert user.get("/api/auth/session").status_code == 401

    relogin = TestClient(audit_env.app).post(
        "/api/auth/login",
        json={"username": "resettarget", "password": temporary},
    )
    assert relogin.status_code == 200
    assert "user_password_reset" in _actions(audit_env)


def test_weak_password_and_duplicate_username_rejected(audit_env: AppEnv) -> None:
    """口令强度与唯一约束在 API 层拒绝。"""
    admin = _login(audit_env, "admin")
    weak = admin.post(
        "/api/users",
        json={"username": "weakuser", "role": "viewer", "password": "short"},
    )
    assert weak.status_code == 400

    _create_user(admin, "dupuser")
    duplicate = admin.post(
        "/api/users",
        json={"username": "dupuser", "role": "viewer", "password": _NEW_PASSWORD},
    )
    assert duplicate.status_code == 409

    bad_role = admin.post(
        "/api/users",
        json={"username": "badrole", "role": "root", "password": _NEW_PASSWORD},
    )
    assert bad_role.status_code == 400


def test_cannot_disable_or_delete_self(audit_env: AppEnv) -> None:
    """禁止禁用/删除当前登录账号，避免自锁。"""
    admin = _login(audit_env, "admin")
    assert admin.put("/api/users/u-admin", json={"disabled": True}).status_code == 400
    assert admin.delete("/api/users/u-admin").status_code == 400


def test_cannot_remove_last_admin(audit_env: AppEnv) -> None:
    """禁止降级/禁用/删除最后一名管理员。"""
    admin = _login(audit_env, "admin")
    assert admin.put("/api/users/u-admin", json={"role": "viewer"}).status_code == 400
    assert admin.put("/api/users/u-admin", json={"disabled": True}).status_code == 400
    assert admin.delete("/api/users/u-admin").status_code == 400


def test_soft_deleted_user_cannot_login(audit_env: AppEnv) -> None:
    """软删除用户无法登录，且审计留痕。"""
    admin = _login(audit_env, "admin")
    user_id = _create_user(admin, "deleteme")
    assert admin.delete(f"/api/users/{user_id}").status_code == 200
    response = TestClient(audit_env.app).post(
        "/api/auth/login",
        json={"username": "deleteme", "password": _NEW_PASSWORD},
    )
    assert response.status_code == 401
    assert "user_delete" in _actions(audit_env)


def test_unauthenticated_user_api_401(auth_env: AppEnv) -> None:
    """未登录访问用户管理 API 返回 401。"""
    client = TestClient(auth_env.app)
    assert client.get("/api/users").status_code == 401
