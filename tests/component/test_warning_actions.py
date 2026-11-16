"""预警确认/解决动作组件测试（F-WARN-02、F-SYS-09）。

覆盖：
- 合法迁移成功（含等级/状态口径与列表一致）
- 非法迁移返回 409（重复确认、已解除再操作）
- 每次操作写审计（actor / 前后状态 / request_id）
- viewer 不可写 → 403
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD, AppEnv

from nom.adapters.clock_system import SystemClock
from nom.adapters.warning_repository_ext import WarningRepositoryExt
from nom.adapters.warning_sqlite import SqliteWarningRepository
from nom.api.errors_handlers import register_exception_handlers
from nom.api.routes.warnings import create_warnings_router
from nom.application.warning_service import WarningService
from nom.domain.warning import WarningRecord, WarningStatus

pytestmark = pytest.mark.component

_NOW = datetime(2026, 11, 10, 8, 0, 0, tzinfo=UTC)


class _AuditStub:
    """记录 ``AuditService.record`` 调用的轻量替身。"""

    def __init__(self) -> None:
        self.records: list[dict[str, object]] = []

    def record(self, **kwargs: object) -> int:
        self.records.append(dict(kwargs))
        return len(self.records)


def _seed(repo: SqliteWarningRepository, warning_id: str = "W1") -> None:
    """写入一条 ACTIVE 预警。"""
    repo.save(
        WarningRecord(
            id=warning_id,
            equipment_id="EQ-001",
            sensor_id="S-001",
            type="rule_trigger",
            severity="major",
            message="测试预警",
            status=WarningStatus.ACTIVE,
            created_at=_NOW,
        )
    )


def _build(tmp_path: Path) -> tuple[TestClient, SqliteWarningRepository, _AuditStub]:
    """构造仅含预警路由的最小应用（内存 fake 审计 + 独立 SQLite）。"""
    clock = SystemClock()
    db_path = tmp_path / "warnings.db"
    repo = SqliteWarningRepository(_db_path=db_path, _clock=clock)
    service = WarningService(_repo=repo, _clock=clock)
    repo_ext = WarningRepositoryExt(db_path=db_path, clock=clock)
    audit = _AuditStub()

    app = FastAPI()

    @app.middleware("http")
    async def _identity(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.username = "operator"
        request.state.role = "operator"
        request.state.request_id = "req-test"
        return await call_next(request)

    register_exception_handlers(app)
    app.include_router(
        create_warnings_router(
            warning_service=service,
            repo_ext=repo_ext,
            clock=clock,
            audit=audit,  # type: ignore[arg-type]
        ),
        prefix="/api",
    )
    return TestClient(app), repo, audit


def _detail(record: dict[str, object]) -> dict[str, object]:
    return json.loads(str(record["detail_json"]))


# ---------------------------------------------------------------------------
# 合法迁移
# ---------------------------------------------------------------------------


def test_ack_active_success(tmp_path: Path) -> None:
    client, repo, _ = _build(tmp_path)
    _seed(repo)

    response = client.post("/api/warnings/W1/ack", params={"by": "operator"})

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 200
    data = body["data"]
    assert data["status"] == "acknowledged"
    assert data["status_label"] == "已确认"
    assert data["acknowledged_by"] == "operator"
    # 分级字段与列表口径一致：level 与 severity 同值
    assert data["level"] == "major"
    assert data["severity"] == "major"


def test_resolve_acknowledged_success(tmp_path: Path) -> None:
    client, repo, _ = _build(tmp_path)
    _seed(repo)
    assert client.post("/api/warnings/W1/ack", params={"by": "operator"}).status_code == 200

    response = client.post("/api/warnings/W1/resolve", params={"by": "operator"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "resolved"
    assert data["status_label"] == "已解决"
    assert data["level"] == "major"


def test_resolve_active_direct(tmp_path: Path) -> None:
    """允许 ACTIVE → RESOLVED 直接解决。"""
    client, repo, _ = _build(tmp_path)
    _seed(repo)

    response = client.post("/api/warnings/W1/resolve", params={"by": "operator"})

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "resolved"


# ---------------------------------------------------------------------------
# 非法迁移 → 409
# ---------------------------------------------------------------------------


def test_duplicate_ack_returns_409(tmp_path: Path) -> None:
    client, repo, _ = _build(tmp_path)
    _seed(repo)
    assert client.post("/api/warnings/W1/ack", params={"by": "operator"}).status_code == 200

    response = client.post("/api/warnings/W1/ack", params={"by": "operator"})

    assert response.status_code == 409
    assert response.json()["code"] == 409


def test_resolve_after_resolved_returns_409(tmp_path: Path) -> None:
    client, repo, _ = _build(tmp_path)
    _seed(repo)
    assert client.post("/api/warnings/W1/resolve", params={"by": "operator"}).status_code == 200

    response = client.post("/api/warnings/W1/resolve", params={"by": "operator"})

    assert response.status_code == 409
    assert response.json()["code"] == 409


def test_ack_after_resolved_returns_409(tmp_path: Path) -> None:
    client, repo, _ = _build(tmp_path)
    _seed(repo)
    assert client.post("/api/warnings/W1/resolve", params={"by": "operator"}).status_code == 200

    response = client.post("/api/warnings/W1/ack", params={"by": "operator"})

    assert response.status_code == 409


def test_missing_warning_returns_404(tmp_path: Path) -> None:
    client, _, _ = _build(tmp_path)

    response = client.post("/api/warnings/UNKNOWN/ack", params={"by": "operator"})

    assert response.json()["code"] == 404


# ---------------------------------------------------------------------------
# 审计留痕
# ---------------------------------------------------------------------------


def test_success_writes_audit_with_actor_states_request_id(tmp_path: Path) -> None:
    client, repo, audit = _build(tmp_path)
    _seed(repo)

    assert client.post("/api/warnings/W1/ack", params={"by": "operator"}).status_code == 200

    records = [r for r in audit.records if r["action"] == "warning_ack"]
    assert len(records) == 1
    record = records[0]
    assert record["result"] == "success"
    assert record["actor"] == "operator"
    assert record["target_id"] == "W1"
    assert record["request_id"] == "req-test"
    detail = _detail(record)
    assert detail["from_status"] == "active"
    assert detail["to_status"] == "acknowledged"


def test_illegal_transition_writes_failure_audit(tmp_path: Path) -> None:
    client, repo, audit = _build(tmp_path)
    _seed(repo)
    assert client.post("/api/warnings/W1/ack", params={"by": "operator"}).status_code == 200

    assert client.post("/api/warnings/W1/ack", params={"by": "operator"}).status_code == 409

    failures = [
        r for r in audit.records if r["action"] == "warning_ack" and r["result"] == "failure"
    ]
    assert len(failures) == 1
    detail = _detail(failures[0])
    assert detail["reason"] == "invalid_transition"
    assert detail["from_status"] == "acknowledged"
    assert detail["to_status"] == "acknowledged"
    assert failures[0]["request_id"] == "req-test"


def test_not_found_writes_failure_audit(tmp_path: Path) -> None:
    client, _, audit = _build(tmp_path)

    client.post("/api/warnings/UNKNOWN/ack", params={"by": "operator"})

    failures = [r for r in audit.records if r["result"] == "failure"]
    assert len(failures) == 1
    assert _detail(failures[0])["reason"] == "not_found"


# ---------------------------------------------------------------------------
# 权限：viewer 不可写
# ---------------------------------------------------------------------------


def test_viewer_cannot_ack_warning(auth_env: AppEnv) -> None:
    client = TestClient(auth_env.app)
    login = client.post(
        "/api/auth/login",
        json={"username": "viewer", "password": PASSWORD},
    )
    assert login.status_code == 200

    response = client.post("/api/warnings/W1/ack", params={"by": "viewer"})

    assert response.status_code == 403
