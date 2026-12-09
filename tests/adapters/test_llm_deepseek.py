"""DeepSeek LLM 适配器的单元测试（ADR-0021）。

全部使用 ``httpx.MockTransport``，不访问任何外部网络。
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from nom.adapters.llm_deepseek import DeepSeekLlmClient, _completions_url
from nom.ports.llm import LlmError, LlmMessage

pytestmark = pytest.mark.unit

_MESSAGES = (LlmMessage(role="user", content="你好"),)


def _client(handler) -> DeepSeekLlmClient:
    return DeepSeekLlmClient(
        endpoint="https://api.deepseek.com/v1",
        model="deepseek-chat",
        api_key="sk-secret-key-123456",
        transport=httpx.MockTransport(handler),
    )


def test_completions_url_normalization() -> None:
    assert _completions_url("https://api.deepseek.com/v1") == (
        "https://api.deepseek.com/v1/chat/completions"
    )
    assert _completions_url("https://api.deepseek.com/v1/") == (
        "https://api.deepseek.com/v1/chat/completions"
    )
    assert _completions_url("https://x/chat/completions") == "https://x/chat/completions"


def test_success_returns_text_and_hashes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"].startswith("Bearer ")
        body = json.loads(request.content)
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": " 建议核查设备 A "}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    result = asyncio.run(_client(handler).complete(_MESSAGES, max_tokens=128, timeout_ms=3000))
    assert result.text == "建议核查设备 A"
    assert len(result.prompt_sha256) == 64
    assert len(result.response_sha256) == 64
    assert result.completion_tokens == 5


def test_auth_error_is_classified() -> None:
    client = _client(lambda request: httpx.Response(401, json={"error": "unauthorized"}))
    with pytest.raises(LlmError) as exc:
        asyncio.run(client.complete(_MESSAGES, max_tokens=64, timeout_ms=1000))
    assert exc.value.kind == "auth"
    assert "sk-secret" not in str(exc.value)


def test_rate_limit_is_classified() -> None:
    client = _client(lambda request: httpx.Response(429))
    with pytest.raises(LlmError) as exc:
        asyncio.run(client.complete(_MESSAGES, max_tokens=64, timeout_ms=1000))
    assert exc.value.kind == "rate_limit"


def test_server_error_is_classified() -> None:
    client = _client(lambda request: httpx.Response(503))
    with pytest.raises(LlmError) as exc:
        asyncio.run(client.complete(_MESSAGES, max_tokens=64, timeout_ms=1000))
    assert exc.value.kind == "http"


def test_timeout_is_classified() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timeout")

    client = _client(handler)
    with pytest.raises(LlmError) as exc:
        asyncio.run(client.complete(_MESSAGES, max_tokens=64, timeout_ms=500))
    assert exc.value.kind == "timeout"


def test_invalid_json_is_classified() -> None:
    client = _client(lambda request: httpx.Response(200, text="not-json"))
    with pytest.raises(LlmError) as exc:
        asyncio.run(client.complete(_MESSAGES, max_tokens=64, timeout_ms=1000))
    assert exc.value.kind == "invalid_response"


def test_empty_api_key_rejected() -> None:
    with pytest.raises(LlmError):
        DeepSeekLlmClient(endpoint="https://x", model="m", api_key="  ")


def test_key_not_leaked_in_network_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom sk-secret-key-123456")

    client = _client(handler)
    with pytest.raises(LlmError) as exc:
        asyncio.run(client.complete(_MESSAGES, max_tokens=64, timeout_ms=500))
    assert exc.value.kind == "network"
    assert "sk-secret-key-123456" not in str(exc.value)
