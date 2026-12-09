"""DeepSeek LLM 适配器（ADR-0021、F-KB-02）。

只使用 ``httpx``（已在依赖锁内）；OpenAI 兼容 ``/chat/completions`` 协议。
错误一律转换为 ``LlmError``，**不做重试**，由调用方降级为模板。

安全：
- API Key 不写入日志、异常消息与返回值；异常文本统一脱敏为 ``sk-***``；
- 不跟随重定向、不访问除配置 endpoint 之外的地址。
"""

from __future__ import annotations

import hashlib
import re
import time

import httpx

from nom.ports.llm import LlmError, LlmMessage, LlmResponse

__all__ = ["DeepSeekLlmClient"]

_KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9_\-]{6,}")


def _redact(text: str) -> str:
    """把可能泄漏的密钥替换为占位符。"""
    return _KEY_PATTERN.sub("sk-***", text)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class DeepSeekLlmClient:
    """DeepSeek（OpenAI 兼容）Chat Completions 客户端。"""

    __slots__ = (
        "_api_key",
        "_endpoint",
        "_max_tokens",
        "_model",
        "_temperature",
        "_timeout_ms",
        "_transport",
    )

    def __init__(
        self,
        *,
        endpoint: str,
        model: str,
        api_key: str,
        timeout_ms: int = 5000,
        max_tokens: int = 512,
        temperature: float = 0.2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise LlmError("config", "LLM 密钥为空")
        self._endpoint = _completions_url(endpoint)
        self._model = model
        self._api_key = api_key.strip()
        self._timeout_ms = timeout_ms
        self._max_tokens = max_tokens
        self._transport = transport
        self._temperature = temperature

    @property
    def model(self) -> str:
        return self._model

    async def complete(
        self,
        messages: tuple[LlmMessage, ...],
        *,
        max_tokens: int,
        timeout_ms: int,
    ) -> LlmResponse:
        """调用一次补全；任何失败都抛 ``LlmError``。"""
        if not messages:
            raise LlmError("invalid_request", "消息列表不能为空")

        payload = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens or self._max_tokens,
            "temperature": self._temperature,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        prompt_text = "".join(f"{m.role}:{m.content}\n" for m in messages)
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout((timeout_ms or self._timeout_ms) / 1000.0),
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                resp = await client.post(self._endpoint, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LlmError("timeout", "LLM 请求超时") from exc
        except httpx.HTTPError as exc:
            raise LlmError("network", _redact(f"LLM 网络错误：{exc}")) from exc

        latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
        if resp.status_code in (401, 403):
            raise LlmError("auth", "LLM 鉴权失败（检查密钥）")
        if resp.status_code == 429:
            raise LlmError("rate_limit", "LLM 触发限流")
        if resp.status_code >= 400:
            raise LlmError("http", _redact(f"LLM 返回 HTTP {resp.status_code}"))

        try:
            body = resp.json()
            text = str(body["choices"][0]["message"]["content"]).strip()
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LlmError("invalid_response", "LLM 响应结构非法") from exc
        if not text:
            raise LlmError("invalid_response", "LLM 返回空文本")

        usage = body.get("usage") if isinstance(body, dict) else None
        prompt_tokens = int(usage.get("prompt_tokens", 0)) if isinstance(usage, dict) else 0
        completion_tokens = int(usage.get("completion_tokens", 0)) if isinstance(usage, dict) else 0
        return LlmResponse(
            text=text,
            model=self._model,
            prompt_sha256=_digest(prompt_text),
            response_sha256=_digest(text),
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )


def _completions_url(endpoint: str) -> str:
    """把配置的 endpoint 归一化为 ``.../chat/completions``。"""
    base = endpoint.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"
