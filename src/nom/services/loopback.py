"""回环 HTTP 内部写客户端（D-03、ADR-0006 §2）。

只读服务不持有可写连接：所有写请求经 ``nom-writer`` 的
``POST /internal/v1/writes`` 提交。不引入 MQ / 缓存 / 注册中心。

``post_fn`` 仅用于组件测试注入内存传输，生产默认走 ``httpx.post``。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from pydantic import BaseModel

from nom.application.errors import AppError, ErrorCode
from nom.domain.audit import AuditRecord
from nom.services.contracts import (
    AuditRecordPayload,
    WriteAck,
    WriteOperation,
    WriteRequest,
)

__all__ = ["LoopbackWriteClient"]

_LOGGER = logging.getLogger("nom.services.loopback")

PostFn = Callable[[str, dict[str, object], float], httpx.Response]


def _default_post(url: str, payload: dict[str, object], timeout: float) -> httpx.Response:
    """默认传输：同步 HTTP POST（回环短连接）。"""
    return httpx.post(url, json=payload, timeout=timeout)


@dataclass(frozen=True, slots=True)
class LoopbackWriteClient:
    """把写请求提交给 ``nom-writer`` 的同步客户端。

    实现 ``nom.ports.audit.AuditWriter`` 协议（``append``），
    因此可直接注入 ``AuditService``，而不必感知 HTTP 细节。
    """

    base_url: str
    timeout_s: float = 2.0
    post_fn: PostFn | None = None

    def append(self, record: AuditRecord) -> int:
        """追加一条审计记录并返回自增 id。"""
        request = WriteRequest(
            operation=WriteOperation.AUDIT_APPEND,
            audit=AuditRecordPayload(
                ts=record.ts,
                action=record.action,
                actor=record.actor,
                role=record.role,
                target_type=record.target_type,
                target_id=record.target_id,
                result=record.result,
                request_id=record.request_id,
                detail_json=record.detail_json,
            ),
        )
        return self.submit(request)

    def call(self, operation: WriteOperation, payload: BaseModel) -> WriteAck:
        """提交非审计写操作（载荷强类型、JSON 文本跨进程）。"""
        request = WriteRequest(operation=operation, payload_json=payload.model_dump_json())
        return self._send(request)

    def submit(self, request: WriteRequest) -> int:
        """提交写请求并返回落库标识（保持既有审计写调用契约）。"""
        return self._send(request).record_id

    def _send(self, request: WriteRequest) -> WriteAck:
        """发送请求；连接失败或队列满统一转为 ``AppError``。"""
        url = f"{self.base_url.rstrip('/')}/internal/v1/writes"
        post = self.post_fn or _default_post
        try:
            response = post(url, request.model_dump(), self.timeout_s)
        except httpx.HTTPError as exc:
            _LOGGER.warning("写服务不可达：%s（%s）", url, exc)
            raise AppError(ErrorCode.UNAVAILABLE, "写服务不可用，请稍后重试") from exc

        if response.status_code == 429:
            raise AppError(ErrorCode.TOO_MANY_REQUESTS, "写队列已满，请稍后重试")
        if response.status_code >= 500:
            raise AppError(ErrorCode.UNAVAILABLE, "写服务内部错误，请稍后重试")
        if response.status_code != 200:
            raise AppError(ErrorCode.BAD_REQUEST, f"写请求被拒绝：{response.status_code}")
        return WriteAck.model_validate(response.json())
