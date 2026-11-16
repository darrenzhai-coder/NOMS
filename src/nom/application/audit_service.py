"""审计应用服务（F-SYS-09、ADR-0015）。

负责把动作、操作人、目标与结果封装成 ``AuditRecord``，并注入时间与
``request_id``。写入通道由端口实现（单写者队列适配器）。
"""

from __future__ import annotations

from nom.application.context import current_request_id
from nom.domain.audit import AuditAction, AuditRecord, AuditResult
from nom.ports.audit import AuditWriter
from nom.ports.clock import Clock

__all__ = ["AuditService"]


class AuditService:
    """审计记录写入服务（不做权限判定，也不吞掉写入异常）。"""

    __slots__ = ("_writer", "_clock")

    def __init__(self, writer: AuditWriter, clock: Clock) -> None:
        self._writer = writer
        self._clock = clock

    def record(
        self,
        *,
        action: AuditAction,
        actor: str,
        role: str,
        target_type: str = "",
        target_id: str = "",
        result: AuditResult = AuditResult.SUCCESS,
        detail_json: str = "",
        request_id: str | None = None,
    ) -> int:
        """写入一条审计记录并返回 id。

        ``detail_json`` 必须是调用方预格式化的 JSON 文本；
        禁止写入口令、令牌、会话值等敏感信息。
        """
        record = AuditRecord(
            ts=self._clock.now_utc().isoformat(),
            actor=actor or "anonymous",
            role=role or "anonymous",
            action=action.value,
            target_type=target_type,
            target_id=target_id,
            result=result.value,
            request_id=request_id if request_id is not None else current_request_id(),
            detail_json=detail_json or "{}",
        )
        return self._writer.append(record)
