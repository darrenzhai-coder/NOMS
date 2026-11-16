"""审计查询与导出组件测试（G06、F-SYS-09、GB/T 46129 7.1.3/7.5.6）。

覆盖分页、时间/操作人/动作/结果过滤、详情、CSV 导出与导出留痕、越权 403。
"""

from __future__ import annotations

import csv
import io

import pytest
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD, AppEnv

pytestmark = pytest.mark.component

_WIDE_START = "2020-01-01T00:00:00+00:00"
_WIDE_END = "2100-01-01T00:00:00+00:00"


def _login(env: AppEnv, username: str) -> TestClient:
    """登录并返回携带会话 Cookie 的客户端。"""
    client = TestClient(env.app)
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return client


def test_admin_can_page_and_filter_audit(audit_env: AppEnv) -> None:
    """管理员可分页查询并按时间、操作人、动作、结果过滤。"""
    admin = _login(audit_env, "admin")
    response = admin.get("/api/audit", params={"page": 1, "pageSize": 5})
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert body["page"] == 1
    assert body["pageSize"] == 5
    assert body["total"] >= 1
    assert len(body["items"]) <= 5
    assert body["items"][0]["action"] == "auth_login_success"

    filtered = admin.get(
        "/api/audit",
        params={
            "page": 1,
            "pageSize": 20,
            "actor": "admin",
            "action": "auth_login_success",
            "result": "success",
            "start": _WIDE_START,
            "end": _WIDE_END,
        },
    )
    assert filtered.status_code == 200
    items = filtered.json()["data"]["items"]
    assert items
    assert all(item["actor"] == "admin" for item in items)
    assert all(item["action"] == "auth_login_success" for item in items)

    empty = admin.get(
        "/api/audit",
        params={"action": "user_delete", "actor": "nobody"},
    )
    assert empty.status_code == 200
    assert empty.json()["data"]["total"] == 0
    assert empty.json()["data"]["items"] == []


def test_invalid_time_filter_returns_400(audit_env: AppEnv) -> None:
    """非法 ISO8601 时间返回 400。"""
    admin = _login(audit_env, "admin")
    response = admin.get("/api/audit", params={"start": "not-a-date"})
    assert response.status_code == 400
    assert response.json()["code"] == 400


def test_audit_detail_and_not_found(audit_env: AppEnv) -> None:
    """按 id 查询详情；不存在返回 404。"""
    admin = _login(audit_env, "admin")
    listing = admin.get("/api/audit", params={"pageSize": 1}).json()["data"]["items"]
    entry_id = listing[0]["id"]
    detail = admin.get(f"/api/audit/{entry_id}")
    assert detail.status_code == 200
    item = detail.json()["data"]
    assert item["id"] == entry_id
    assert item["hash"]
    assert item["prevHash"]

    missing = admin.get("/api/audit/99999999")
    assert missing.status_code == 404


def test_export_csv_and_export_audit_recorded(audit_env: AppEnv) -> None:
    """CSV 可解析，且导出动作自身写审计。"""
    admin = _login(audit_env, "admin")
    response = admin.post("/api/audit/export", json={"action": "auth_login_success"})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "audit-export.csv" in response.headers.get("content-disposition", "")

    text = response.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][:4] == ["id", "ts", "actor", "role"]
    assert len(rows) >= 2

    exported = admin.get("/api/audit", params={"action": "audit_export"})
    assert exported.status_code == 200
    assert exported.json()["data"]["total"] >= 1
    assert audit_env.audit_repository.verify_chain() is True  # type: ignore[union-attr]


@pytest.mark.parametrize("username", ["viewer", "operator"])
def test_non_admin_cannot_query_or_export(audit_env: AppEnv, username: str) -> None:
    """非管理员查询/详情/导出一律 403。"""
    client = _login(audit_env, username)
    assert client.get("/api/audit").status_code == 403
    assert client.get("/api/audit/1").status_code == 403
    assert client.post("/api/audit/export", json={}).status_code == 403


def test_unauthenticated_audit_401(audit_env: AppEnv) -> None:
    """未登录访问审计接口返回 401。"""
    client = TestClient(audit_env.app)
    assert client.get("/api/audit").status_code == 401
    assert client.post("/api/audit/export", json={}).status_code == 401


def test_page_size_limit(audit_env: AppEnv) -> None:
    """pageSize 超过 200 被请求模型拒绝。"""
    admin = _login(audit_env, "admin")
    response = admin.get("/api/audit", params={"pageSize": 201})
    assert response.status_code == 400
