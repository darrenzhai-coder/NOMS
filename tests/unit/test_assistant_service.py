"""AI 运维助手服务的单元测试（F-KB-02、ADR-0021、C-AI-12）。"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import pytest

from nom.application.assistant_service import AssistantService
from nom.application.config import LlmConfig
from nom.domain.audit import AuditAction
from nom.ports.clock import Clock
from nom.ports.llm import LlmError, LlmResponse

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 11, 19, 10, 0, 0, tzinfo=UTC)


class _FixedClock(Clock):
    def now_utc(self) -> datetime:
        return _NOW

    def now(self) -> datetime:
        return _NOW

    def monotonic(self) -> float:
        return 0.0


class _FakeLlm:
    def __init__(
        self, *, text: str = "建议先核查 RCP-001。", error: LlmError | None = None
    ) -> None:
        self._text = text
        self._error = error
        self.calls = 0

    @property
    def model(self) -> str:
        return "fake-model"

    async def complete(self, messages, *, max_tokens: int, timeout_ms: int) -> LlmResponse:
        self.calls += 1
        assert messages[0].role == "system"
        if self._error is not None:
            raise self._error
        return LlmResponse(
            text=self._text,
            model="fake-model",
            prompt_sha256="a" * 64,
            response_sha256="b" * 64,
            latency_ms=12.5,
        )


class _FakeAudit:
    def __init__(self) -> None:
        self.records: list[dict] = []

    def record(self, **kwargs) -> int:
        self.records.append(kwargs)
        return len(self.records)


def _service(llm=None, *, enabled: bool = True, audit=None) -> AssistantService:
    return AssistantService(
        config=LlmConfig(enabled=enabled, api_key="sk-test"),
        clock=_FixedClock(),
        llm=llm,
        audit=audit,
    )


def test_disabled_returns_template_without_calling_llm() -> None:
    llm = _FakeLlm()
    service = _service(llm, enabled=False)
    reply = asyncio.run(service.ask("当前风险最高的设备？"))
    assert reply.mode == "template"
    assert reply.status == "disabled"
    assert llm.calls == 0
    assert reply.requires_human_approval is True


def test_missing_llm_degrades_to_template() -> None:
    service = _service(None, enabled=True)
    reply = asyncio.run(service.ask("当前风险最高的设备？"))
    assert reply.status == "degraded"
    assert "未配置 API Key" in reply.degrade_reason


def test_llm_success_marks_mode_llm_and_keeps_decision_scope() -> None:
    audit = _FakeAudit()
    service = _service(_FakeLlm(), audit=audit)
    reply = asyncio.run(service.ask("当前风险最高的设备？"))
    assert reply.mode == "llm"
    assert reply.status == "ok"
    assert reply.decision_scope == "advisory"
    assert reply.requires_human_approval is True
    assert audit.records[0]["action"] == AuditAction.LLM_QUERY


def test_llm_error_degrades_and_audits_fallback() -> None:
    audit = _FakeAudit()
    service = _service(_FakeLlm(error=LlmError("timeout", "超时")), audit=audit)
    reply = asyncio.run(service.ask("当前风险最高的设备？"))
    assert reply.mode == "template"
    assert reply.status == "degraded"
    assert "timeout" in reply.degrade_reason
    assert audit.records[0]["action"] == AuditAction.LLM_FALLBACK


def test_status_reflects_degradation() -> None:
    disabled = _service(_FakeLlm(), enabled=False).status()
    assert disabled["state"] == "disabled"
    degraded = _service(None, enabled=True).status()
    assert degraded["state"] == "degraded"
    ok = _service(_FakeLlm()).status()
    assert ok["state"] == "ok"


def test_audit_detail_does_not_contain_answer_text() -> None:
    audit = _FakeAudit()
    service = _service(_FakeLlm(text="这是模型原文，不应进入审计"), audit=audit)
    asyncio.run(service.ask("问题"))
    detail = json.loads(audit.records[0]["detail_json"])
    assert "这是模型原文" not in json.dumps(detail, ensure_ascii=False)
    assert detail["result"].startswith("ok:")
