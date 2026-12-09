"""AI 助手接口的组件测试（F-KB-02、ADR-0021）。

不启用 RBAC 中间件，仅验证契约与降级行为。
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nom.api.errors_handlers import register_exception_handlers
from nom.api.routes.assistant import create_assistant_router
from nom.application.assistant_service import AssistantService
from nom.application.config import LlmConfig
from nom.ports.clock import Clock

pytestmark = pytest.mark.component


class _FixedClock(Clock):
    def now_utc(self) -> datetime:
        return datetime(2026, 11, 19, 10, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.now_utc()

    def monotonic(self) -> float:
        return 0.0


def _client(*, enabled: bool = False) -> TestClient:
    service = AssistantService(
        config=LlmConfig(enabled=enabled),
        clock=_FixedClock(),
        llm=None,
    )
    app = FastAPI()
    app.include_router(create_assistant_router(service))
    register_exception_handlers(app)
    return TestClient(app)


def test_status_endpoint_reports_disabled() -> None:
    body = _client().get("/api/assistant/status").json()
    assert body["code"] == 200
    assert body["data"]["state"] == "disabled"
    assert body["data"]["decisionScope"] == "advisory"


def test_context_endpoint_returns_redacted_snapshot() -> None:
    body = _client().get("/api/assistant/context").json()
    assert body["code"] == 200
    payload = body["data"]["payload"]
    assert payload["dataSource"] == "simulated"
    assert "反应堆冷却剂泵" not in str(payload)


def test_chat_endpoint_degrades_to_template() -> None:
    body = (
        _client()
        .post(
            "/api/assistant/chat",
            json={"question": "当前风险最高的设备？"},
        )
        .json()
    )
    assert body["code"] == 200
    data = body["data"]
    assert data["mode"] == "template"
    assert data["status"] == "disabled"
    assert data["requiresHumanApproval"] is True
    assert data["decisionScope"] == "advisory"


def test_chat_rejects_empty_question() -> None:
    # 项目统一异常处理把请求校验错误映射为 400（ErrorCode.BAD_REQUEST）。
    resp = _client().post("/api/assistant/chat", json={"question": ""})
    assert resp.status_code == 400
