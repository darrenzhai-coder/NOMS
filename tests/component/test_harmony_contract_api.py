"""鸿蒙联调契约接口组件测试（主文档 §6.3 的 13 条）。

覆盖：成功路径、未认证 401、越权 403、404/400 分支；诊断 run 视为写操作。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD, AppEnv

from nom.adapters.clock_system import SystemClock
from nom.adapters.warning_sqlite import SqliteWarningRepository
from nom.application.diagnosis_demo import reset_runtime_records
from nom.domain.warning import WarningRecord, WarningStatus

pytestmark = pytest.mark.component

_NOW = datetime(2026, 11, 19, 8, 0, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clean_runtime_diagnosis() -> None:
    """清空进程内诊断记录，避免用例间串扰。"""
    reset_runtime_records()


def _login(env: AppEnv, username: str = "viewer") -> TestClient:
    """登录并返回携带会话 Cookie 的客户端。"""
    client = TestClient(env.app)
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return client


def _seed_warning(tmp_path: Path, warning_id: str = "W-CONTRACT-1") -> None:
    """向测试库写入一条 ACTIVE 预警。"""
    repo = SqliteWarningRepository(_db_path=tmp_path / "nom.db", _clock=SystemClock())
    repo.save(
        WarningRecord(
            id=warning_id,
            equipment_id="SG-001",
            sensor_id="S-001",
            type="rule_trigger",
            severity="major",
            message="契约测试预警",
            status=WarningStatus.ACTIVE,
            created_at=_NOW,
        )
    )


# ---------------------------------------------------------------------------
# A. 认证
# ---------------------------------------------------------------------------


def test_auth_me_unauthenticated_returns_401(auth_env: AppEnv) -> None:
    assert TestClient(auth_env.app).get("/api/auth/me").status_code == 401


def test_auth_me_returns_user(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 200
    assert body["data"]["user"]["username"] == "viewer"
    assert body["data"]["user"]["role"] == "viewer"
    assert body["data"]["user"]["mustChangePassword"] is False


def test_change_password_bad_old_returns_401(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post(
        "/api/auth/change-password",
        json={"old_password": "wrong-password", "new_password": "Nom@2026new"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == 401


def test_change_password_policy_violation_returns_400(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post(
        "/api/auth/change-password",
        json={"old_password": PASSWORD, "new_password": "123"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == 400


def test_change_password_success_returns_null_data(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post(
        "/api/auth/change-password",
        json={"old_password": PASSWORD, "new_password": "Nom@2026new"},
    )

    assert response.status_code == 200
    assert response.json()["data"] is None
    # 会话版本已递增，当前操作者的 Cookie 被刷新，仍可访问。
    assert client.get("/api/auth/me").status_code == 200


def test_change_password_unauthenticated_returns_401(auth_env: AppEnv) -> None:
    response = TestClient(auth_env.app).post(
        "/api/auth/change-password",
        json={"old_password": PASSWORD, "new_password": "Nom@2026new"},
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# B. 设备
# ---------------------------------------------------------------------------


def test_equipment_health_success(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get("/api/equipment/SG-001/health")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["score"] == 58
    assert data["level"] == "AT_RISK"
    assert data["trendDirection"] == "down"
    assert data["status"] == "confirmed"
    assert isinstance(data["confidence"], float)
    assert data["computedAt"]


def test_equipment_health_unknown_returns_404(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get("/api/equipment/UNKNOWN-999/health")

    assert response.status_code == 404
    assert response.json()["code"] == 404


def test_equipment_telemetry_success(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get(
        "/api/equipment/SG-001/telemetry",
        params={"from": "2026-11-19T00:00:00Z", "to": "2026-11-19T06:00:00Z"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert isinstance(data, list)
    assert data
    assert len(data) <= 500
    assert set(data[0]) == {"observedAt", "metric", "value", "quality", "unit"}
    assert data[0]["quality"] in {"good", "suspect", "bad", "missing", "unknown"}


def test_equipment_telemetry_missing_range_returns_400(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get("/api/equipment/SG-001/telemetry")

    assert response.status_code == 400
    assert response.json()["code"] == 400


def test_equipment_telemetry_invalid_time_returns_400(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get(
        "/api/equipment/SG-001/telemetry",
        params={"from": "not-a-time", "to": "2026-11-19T06:00:00Z"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == 400


def test_equipment_telemetry_unknown_returns_404(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get(
        "/api/equipment/UNKNOWN-999/telemetry",
        params={"from": "2026-11-19T00:00:00Z", "to": "2026-11-19T06:00:00Z"},
    )

    assert response.status_code == 404


def test_equipment_quality_success(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get(
        "/api/equipment/SG-001/quality",
        params={"from": "2026-11-19T00:00:00Z", "to": "2026-11-19T06:00:00Z"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data
    assert set(data[0]) == {"sensorId", "observedAt", "grade", "reasons"}


# ---------------------------------------------------------------------------
# C. 诊断
# ---------------------------------------------------------------------------


def test_diagnosis_run_by_operator(auth_env: AppEnv) -> None:
    client = _login(auth_env, "operator")

    response = client.post("/api/diagnosis/run", json={"equipment_id": "SG-001"})

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 200
    task_id = body["data"]["task_id"]
    assert task_id
    assert body["data"]["status"] == "queued"

    listing = client.get("/api/diagnosis", params={"page": 1, "page_size": 20})
    assert listing.status_code == 200
    payload = listing.json()["data"]
    assert payload["total"] == 3
    assert payload["items"][0]["id"] == task_id


def test_diagnosis_run_by_viewer_returns_403(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post("/api/diagnosis/run", json={"equipment_id": "SG-001"})

    assert response.status_code == 403
    assert response.json()["code"] == 403


def test_diagnosis_run_unauthenticated_returns_401(auth_env: AppEnv) -> None:
    response = TestClient(auth_env.app).post("/api/diagnosis/run", json={"equipment_id": "SG-001"})
    assert response.status_code == 401


def test_diagnosis_run_unknown_equipment_returns_404(auth_env: AppEnv) -> None:
    client = _login(auth_env, "operator")

    response = client.post("/api/diagnosis/run", json={"equipment_id": "UNKNOWN-999"})

    assert response.status_code == 404


def test_diagnosis_list_paging_fields(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get("/api/diagnosis", params={"page": 1, "page_size": 1})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["page"] == 1
    assert data["page_size"] == 1
    assert len(data["items"]) == 1
    assert data["total"] >= 2
    assert set(data["items"][0]) == {
        "id",
        "equipmentId",
        "equipmentName",
        "verdict",
        "status",
        "createdAt",
        "ruleVersion",
    }


def test_diagnosis_detail_has_contract_extras(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get("/api/diagnosis/DG-2026-001")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == "DG-2026-001"
    assert len(data["contributions"]) == 3
    assert sum(item["weight"] for item in data["contributions"]) == 100
    assert isinstance(data["similarCases"], list)
    # 既有字段保持不变。
    assert "evidence" in data and "recommendation" in data


# ---------------------------------------------------------------------------
# D. 预警处理
# ---------------------------------------------------------------------------


def test_warning_handle_acknowledge_success(auth_env: AppEnv, tmp_path: Path) -> None:
    _seed_warning(tmp_path)
    client = _login(auth_env, "operator")

    response = client.put(
        "/api/warnings/W-CONTRACT-1/handle",
        json={"action": "acknowledge", "comment": "已核对趋势", "operator": "operator"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "acknowledged"


def test_warning_handle_invalid_action_returns_409(auth_env: AppEnv, tmp_path: Path) -> None:
    _seed_warning(tmp_path)
    client = _login(auth_env, "operator")

    response = client.put(
        "/api/warnings/W-CONTRACT-1/handle",
        json={"action": "explode", "comment": "", "operator": "operator"},
    )

    assert response.status_code == 409
    assert response.json()["code"] == 409


def test_warning_handle_missing_returns_404(auth_env: AppEnv) -> None:
    client = _login(auth_env, "operator")

    response = client.put(
        "/api/warnings/UNKNOWN-W/handle",
        json={"action": "resolve", "comment": "", "operator": "operator"},
    )

    assert response.status_code == 404


def test_warning_handle_by_viewer_returns_403(auth_env: AppEnv, tmp_path: Path) -> None:
    _seed_warning(tmp_path)
    client = _login(auth_env)

    response = client.put(
        "/api/warnings/W-CONTRACT-1/handle",
        json={"action": "acknowledge", "comment": "", "operator": "viewer"},
    )

    assert response.status_code == 403


# ---------------------------------------------------------------------------
# E. 知识库
# ---------------------------------------------------------------------------


def test_kb_search_hit(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post("/api/kb/search", json={"keyword": "振动"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] >= 1
    assert {"id", "title", "category", "snippet", "updatedAt"} <= set(data["items"][0])


def test_kb_search_no_hit_returns_empty(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post("/api/kb/search", json={"keyword": "不存在的关键词xyz"})

    assert response.status_code == 200
    assert response.json()["data"] == {"items": [], "total": 0}


def test_kb_entries_returns_array(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.get("/api/kb/entries", params={"category": "设备诊断"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert isinstance(data, list) and data
    assert all(item["category"] == "设备诊断" for item in data)


def test_chat_template_answer(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post("/api/chat", json={"question": "冷却剂泵振动异常怎么处理"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "template"
    assert data["references"]
    assert data["question"]


def test_chat_no_evidence(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    response = client.post("/api/chat", json={"question": "今天食堂吃什么"})

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "no_evidence"


def test_kb_unauthenticated_returns_401(auth_env: AppEnv) -> None:
    assert TestClient(auth_env.app).get("/api/kb/entries").status_code == 401


# ---------------------------------------------------------------------------
# F. 系统与数据源
# ---------------------------------------------------------------------------


def test_system_platform_admin_success(auth_env: AppEnv) -> None:
    client = _login(auth_env, "admin")

    response = client.get("/api/system/platform")

    assert response.status_code == 200
    data = response.json()["data"]
    expected = {
        "version",
        "os",
        "arch",
        "storage",
        "glibc",
        "buildTime",
        "dataDir",
        "configDir",
        "logDir",
        "fsType",
        "networkFs",
        "upx",
        "modelVersion",
        "locale",
        "utf8",
    }
    assert set(data) == expected
    assert data["os"] == "linux"
    assert data["arch"] == "x86_64"


def test_system_platform_viewer_returns_403(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    assert client.get("/api/system/platform").status_code == 403


def test_data_sources_admin_success(auth_env: AppEnv) -> None:
    client = _login(auth_env, "admin")

    response = client.get("/api/data-sources")

    assert response.status_code == 200
    assert isinstance(response.json()["data"], list)


def test_data_sources_viewer_returns_403(auth_env: AppEnv) -> None:
    client = _login(auth_env)

    assert client.get("/api/data-sources").status_code == 403
