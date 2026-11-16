"""审计写入点与不可篡改组件测试（F-SYS-09、AC-SYS-07）。

覆盖登录成功/失败、登出、越权拒绝留痕、哈希链校验、篡改检测与队列满 429。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD, AppEnv, build_env

from nom.application.errors import AppError, ErrorCode
from nom.domain.audit import AuditRecord

pytestmark = pytest.mark.component


def _login(env: AppEnv, username: str, password: str = PASSWORD) -> TestClient:
    client = TestClient(env.app)
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    return client if response.status_code == 200 else client


def _actions(env: AppEnv) -> list[str]:
    assert env.audit_repository is not None
    return [entry.action for entry in env.audit_repository.list_entries()]


def test_login_success_is_recorded(audit_env: AppEnv) -> None:
    client = _login(audit_env, "admin")
    assert client.get("/api/auth/session").status_code == 200
    assert "auth_login_success" in _actions(audit_env)
    assert audit_env.audit_repository is not None
    assert audit_env.audit_repository.verify_chain() is True


def test_login_failure_is_recorded(audit_env: AppEnv) -> None:
    client = TestClient(audit_env.app)
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "Wrong@2026"},
    )
    assert response.status_code == 401
    entries = audit_env.audit_repository.list_entries()  # type: ignore[union-attr]
    assert [e.action for e in entries] == ["auth_login_failure"]
    assert entries[0].result == "failure"
    assert "Wrong@2026" not in entries[0].detail_json


def test_logout_and_password_change_are_recorded(audit_env: AppEnv) -> None:
    client = _login(audit_env, "admin")
    assert (
        client.put(
            "/api/auth/password",
            json={"old_password": PASSWORD, "new_password": "NewNom@2026"},
        ).status_code
        == 200
    )
    assert client.post("/api/auth/logout").status_code == 200

    actions = _actions(audit_env)
    assert "auth_password_change" in actions
    assert "auth_logout" in actions
    assert audit_env.audit_repository.verify_chain() is True  # type: ignore[union-attr]


def test_access_denied_is_recorded(audit_env: AppEnv) -> None:
    client = _login(audit_env, "viewer")
    response = client.post("/api/warnings/W1/ack", params={"by": "viewer"})
    assert response.status_code == 403

    denied = [
        entry
        for entry in audit_env.audit_repository.list_entries()  # type: ignore[union-attr]
        if entry.action == "access_denied"
    ]
    assert len(denied) == 1
    assert denied[0].actor == "viewer"
    assert denied[0].target_id == "/api/warnings/W1/ack"
    assert denied[0].result == "denied"
    assert audit_env.audit_repository.verify_chain() is True  # type: ignore[union-attr]


def test_chain_detects_tampering_after_trigger_removed(audit_env: AppEnv) -> None:
    client = _login(audit_env, "admin")
    assert client.get("/api/warnings").status_code == 200

    connection = sqlite3.connect(audit_env.repository._db_path)  # type: ignore[attr-defined]
    try:
        connection.execute("DROP TRIGGER trg_audit_log_no_update")
        connection.execute(
            "UPDATE audit_log SET detail_json = '{\"tampered\":true}' "
            "WHERE id = (SELECT MIN(id) FROM audit_log)"
        )
        connection.commit()
    finally:
        connection.close()

    assert audit_env.audit_repository.verify_chain() is False  # type: ignore[union-attr]


class _FullWriter:
    """模拟写队列已满的审计端口。"""

    def append(self, record: AuditRecord) -> int:
        raise AppError(ErrorCode.TOO_MANY_REQUESTS, "写队列已满，请稍后重试")


def test_queue_full_returns_429(tmp_path: Path) -> None:
    env = build_env(tmp_path, audit_writer=_FullWriter())
    client = TestClient(env.app)
    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": PASSWORD},
    )
    assert response.status_code == 429
    assert response.json()["code"] == 429
