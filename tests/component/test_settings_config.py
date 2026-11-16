"""平台配置读写组件测试（G17、F-SYS-01、GB/T 46129 7.5.4）。

覆盖读取、合法保存落盘、非法保存原值不变、自检反映新值、越权 403 与审计留痕。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD

from nom.adapters.audit_sqlite import SqliteAuditRepository
from nom.adapters.auth_repository import AuthRepository
from nom.adapters.clock_system import SystemClock
from nom.adapters.config_override import write_settings_override
from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.adapters.rng_system import SystemRng
from nom.adapters.write_queue import SqliteWriteQueue
from nom.api.app import create_app
from nom.application.audit_service import AuditService
from nom.application.config import (
    AppConfig,
    AuthConfig,
    ConcurrencyConfig,
    DataConfig,
    PlatformConfig,
    Settings,
)
from nom.application.settings_service import SettingsService
from nom.db.schema import upgrade_to_head
from nom.domain.auth import hash_password
from nom.self_check_runner import collect_checks

pytestmark = pytest.mark.component

_LEGAL_RETENTION = {
    "retentionDays": 600,
    "timeSeriesDays": 600,
    "structuredDays": 600,
    "unstructuredDays": 600,
    "auditDays": 0,
}
_THRESHOLDS = {
    "confidenceHigh": 0.75,
    "confidenceLow": 0.45,
    "minValidSensors": 4,
    "healthWeights": {
        "anomaly": 30,
        "faultProb": 25,
        "lifeConsumed": 25,
        "rulLow": 20,
    },
    "qualityJumpRateLimit": 0.25,
    "qualityFlatlinePoints": 10,
}


@pytest.fixture
def settings_env(tmp_path: Path):
    """构造带 SettingsService、审计与自检的应用。"""
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    repository = AuthRepository(db_path)
    salt = b"\x5a" * 32
    digest = hash_password(PASSWORD, salt)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    for user_id, username, role in (
        ("u-admin", "admin", "admin"),
        ("u-viewer", "viewer", "viewer"),
    ):
        repository.create_user(
            id=user_id,
            username=username,
            password_hash=digest,
            salt=salt.hex(),
            role=role,
            is_first_login=False,
            now=now,
        )

    settings = Settings(
        app=AppConfig(),
        data=DataConfig(db_path=db_path),
        platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False),
        auth=AuthConfig(csrf_enabled=False, bootstrap_admin="disabled"),
        concurrency=ConcurrencyConfig(write_queue_max=64, write_queue_timeout_ms=1000),
    )
    config_path = tmp_path / "local.yaml"
    service = SettingsService(
        settings,
        persist=lambda candidate: write_settings_override(config_path, candidate),
    )
    queue = SqliteWriteQueue(db_path, max_size=64, timeout_ms=1000)
    audit_repository = SqliteAuditRepository(db_path, submit=queue.submit)
    app = create_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        clock=SystemClock(),
        rng=SystemRng(),
        auth_repository=repository,
        audit=AuditService(writer=audit_repository, clock=SystemClock()),
        audit_reader=audit_repository,
        settings_service=service,
        collect=lambda: collect_checks(service.current(), platform=FakePlatform()),
    )
    try:
        yield TestClient(app), service, config_path, audit_repository
    finally:
        queue.close()


def _login(client: TestClient, username: str) -> None:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text


def _read_override(path: Path) -> dict:
    assert path.is_file()
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_read_settings_as_admin(settings_env) -> None:
    """管理员可读取当前阈值与保留期。"""
    client, _service, _path, _audit = settings_env
    _login(client, "admin")
    response = client.get("/api/settings")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["retention"]["retentionDays"] == 540
    assert data["thresholds"]["healthWeights"]["anomaly"] == 30
    assert data["thresholds"]["qualityFlatlinePoints"] == 10
    assert data["dataSources"] == []


def test_viewer_cannot_read_or_write_settings(settings_env) -> None:
    """非管理员读取/保存配置均 403。"""
    client, _service, _path, _audit = settings_env
    _login(client, "viewer")
    assert client.get("/api/settings").status_code == 403
    assert client.put("/api/settings", json={"retention": _LEGAL_RETENTION}).status_code == 403


def test_legal_save_persists_and_self_check_reflects(settings_env) -> None:
    """合法保存落盘，读取与自检均反映新值，并写配置变更审计。"""
    client, _service, path, audit_repository = settings_env
    _login(client, "admin")
    response = client.put(
        "/api/settings",
        json={"thresholds": _THRESHOLDS, "retention": _LEGAL_RETENTION},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["retention"]["retentionDays"] == 600

    stored = _read_override(path)
    assert stored["data"]["retention_days"] == 600
    assert stored["data"]["retention"]["time_series_days"] == 600
    assert stored["diagnosis"]["confidence"]["high"] == 0.75

    self_check = client.get("/api/self-check")
    assert self_check.status_code == 200
    checks = {item["name"]: item["message"] for item in self_check.json()["data"]["checks"]}
    assert "保留期 600 天" in checks["config"]

    entries = [e for e in audit_repository.list_entries() if e.action == "config_change"]
    assert entries
    assert entries[-1].result == "success"


def test_illegal_save_keeps_original_values(settings_env) -> None:
    """非法配置返回 400，磁盘与内存原值均不变。"""
    client, service, path, _audit = settings_env
    _login(client, "admin")
    assert (
        client.put(
            "/api/settings",
            json={"thresholds": _THRESHOLDS, "retention": _LEGAL_RETENTION},
        ).status_code
        == 200
    )

    illegal = dict(_LEGAL_RETENTION)
    illegal["retentionDays"] = 0
    response = client.put("/api/settings", json={"retention": illegal})
    assert response.status_code == 400
    assert response.json()["code"] == 400

    assert service.current().data.retention_days == 600
    assert _read_override(path)["data"]["retention_days"] == 600

    conflict = dict(_THRESHOLDS)
    conflict["confidenceLow"] = 0.9
    conflict["confidenceHigh"] = 0.5
    bad_threshold = client.put(
        "/api/settings",
        json={"thresholds": conflict, "retention": _LEGAL_RETENTION},
    )
    assert bad_threshold.status_code == 400
    assert service.current().diagnosis.confidence_high == 0.75


def test_illegal_save_writes_failure_audit(settings_env) -> None:
    """非法保存也写失败审计，便于追溯。"""
    client, _service, _path, audit_repository = settings_env
    _login(client, "admin")
    bad = dict(_LEGAL_RETENTION)
    bad["timeSeriesDays"] = 0
    assert client.put("/api/settings", json={"retention": bad}).status_code == 400
    failures = [
        entry
        for entry in audit_repository.list_entries()
        if entry.action == "config_change" and entry.result == "failure"
    ]
    assert failures
    assert audit_repository.verify_chain() is True


def test_unauthenticated_settings_401(settings_env) -> None:
    """未登录访问配置接口返回 401。"""
    client, _service, _path, _audit = settings_env
    assert client.get("/api/settings").status_code == 401
    assert client.put("/api/settings", json={"retention": _LEGAL_RETENTION}).status_code == 401
