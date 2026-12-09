"""预警状态转换与反馈端点（F-WARN-02、F-SYS-09）。

每个写操作成功后/失败后均写审计（ADR-0015）；未注入审计服务时跳过。
非法状态迁移统一返回 409（``ErrorCode.CONFLICT``），并由领域状态机判定。
路由路径不带 ``/api`` 前缀：由 ``create_warnings_router`` 挂载时统一加前缀。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable

from fastapi import APIRouter, Query, Request

from nom.api.schemas.envelope import Envelope
from nom.api.schemas.harmony import WarningHandleRequest
from nom.application.audit_service import AuditService
from nom.application.context import REQUEST_ID_HEADER
from nom.application.errors import AppError, ErrorCode
from nom.application.warning_service import WarningService
from nom.domain.audit import AuditAction, AuditResult
from nom.domain.warning import WarningRecord, WarningStatus
from nom.domain.warning_state import InvalidWarningTransitionError

__all__ = ["register_action_routes"]

_LOGGER = logging.getLogger("nom.api.routes.warnings")

#: 与列表接口一致的等级/状态中文口径（避免两套展示）。
_STATUS_LABELS: dict[str, str] = {
    WarningStatus.ACTIVE.value: "待处理",
    WarningStatus.ACKNOWLEDGED.value: "已确认",
    WarningStatus.SILENCED.value: "已静默",
    WarningStatus.RESOLVED.value: "已解决",
}

#: 契约 ``PUT /api/warnings/{id}/handle`` 的动作映射（非法动作返回 409）。
_HANDLE_ACTIONS: dict[str, tuple[AuditAction, WarningStatus]] = {
    "acknowledge": (AuditAction.WARNING_ACK, WarningStatus.ACKNOWLEDGED),
    "resolve": (AuditAction.WARNING_RESOLVE, WarningStatus.RESOLVED),
    "silence": (AuditAction.WARNING_SILENCE, WarningStatus.SILENCED),
}


def _request_id(request: Request) -> str:
    """取请求追踪 ID（优先中间件写入的 ``request.state``）。"""
    value = getattr(request.state, "request_id", "")
    return str(value) if value else request.headers.get(REQUEST_ID_HEADER, "")


def _actor(request: Request, by: str | None = None) -> str:
    """审计操作人：显式 ``by`` 优先，其次会话用户名。"""
    return by or str(getattr(request.state, "username", "") or "anonymous")


def _serialize(warning: WarningRecord) -> dict[str, object]:
    """序列化预警，字段口径与列表/详情接口保持一致。"""
    return {
        "id": warning.id,
        "equipment_id": warning.equipment_id,
        "sensor_id": warning.sensor_id,
        "type": warning.type,
        "severity": warning.severity,
        "level": warning.severity,
        "message": warning.message,
        "status": warning.status.value,
        "status_label": _STATUS_LABELS.get(warning.status.value, warning.status.value),
        "acknowledged_at": warning.acknowledged_at.isoformat() if warning.acknowledged_at else None,
        "acknowledged_by": warning.acknowledged_by,
        "feedback": warning.feedback,
        "feedback_at": warning.feedback_at.isoformat() if warning.feedback_at else None,
        "feedback_by": warning.feedback_by,
    }


def register_action_routes(
    router: APIRouter,
    *,
    warning_service: WarningService,
    audit: AuditService | None,
) -> None:
    """注册预警状态转换与反馈端点。"""

    def _record(
        request: Request,
        action: AuditAction,
        warning_id: str,
        result: AuditResult,
        detail: dict[str, object] | None = None,
    ) -> None:
        """写预警操作审计（含 actor/前后状态/request_id）。"""
        if audit is None:
            return
        audit.record(
            action=action,
            actor=_actor(request),
            role=str(getattr(request.state, "role", "") or "anonymous"),
            target_type="warning",
            target_id=warning_id,
            result=result,
            detail_json=json.dumps(detail or {}, ensure_ascii=False),
            request_id=_request_id(request),
        )

    def _transition(
        request: Request,
        warning_id: str,
        *,
        action: AuditAction,
        target: WarningStatus,
        by: str | None,
        operation: Callable[[], WarningRecord | None],
        extra_detail: dict[str, object] | None = None,
        raise_on_missing: bool = False,
    ) -> Envelope:
        """执行一次状态迁移：合法则成功，非法返回 409，不存在返回 404。

        ``raise_on_missing`` 为真时缺失预警直接以 HTTP 404 抛出（契约端点），
        既有端点保持原有 ``code=404`` 信封不动。
        """
        actor = _actor(request, by)
        extra = extra_detail or {}
        before = warning_service.get(warning_id)
        if before is None:
            _record(
                request,
                action,
                warning_id,
                AuditResult.FAILURE,
                {"reason": "not_found", "actor": actor, "to_status": target.value, **extra},
            )
            if raise_on_missing:
                raise AppError(ErrorCode.NOT_FOUND, f"预警不存在：{warning_id}")
            return Envelope.failure(ErrorCode.NOT_FOUND, f"预警不存在：{warning_id}")

        try:
            updated = operation()
        except InvalidWarningTransitionError as exc:
            _record(
                request,
                action,
                warning_id,
                AuditResult.FAILURE,
                {
                    "reason": "invalid_transition",
                    "actor": actor,
                    "from_status": before.status.value,
                    "to_status": target.value,
                    **extra,
                },
            )
            raise AppError(ErrorCode.CONFLICT, str(exc)) from exc

        if updated is None:
            _record(
                request,
                action,
                warning_id,
                AuditResult.FAILURE,
                {"reason": "not_found", "actor": actor, "to_status": target.value, **extra},
            )
            if raise_on_missing:
                raise AppError(ErrorCode.NOT_FOUND, f"预警不存在：{warning_id}")
            return Envelope.failure(ErrorCode.NOT_FOUND, f"预警不存在：{warning_id}")

        _record(
            request,
            action,
            warning_id,
            AuditResult.SUCCESS,
            {
                "actor": actor,
                "from_status": before.status.value,
                "to_status": updated.status.value,
                **extra,
            },
        )
        _LOGGER.info(
            "预警状态迁移：%s %s → %s by %s",
            warning_id,
            before.status.value,
            updated.status.value,
            actor,
        )
        return Envelope.success(_serialize(updated))

    @router.post(
        "/warnings/{warning_id}/ack",
        response_model=Envelope,
        summary="确认预警",
        description="将预警状态从 active 转换为 acknowledged；非法迁移返回 409。",
    )
    async def acknowledge_warning(
        request: Request,
        warning_id: str,
        by: str = Query(..., description="操作人标识"),
    ) -> Envelope:
        """确认预警。"""
        return _transition(
            request,
            warning_id,
            action=AuditAction.WARNING_ACK,
            target=WarningStatus.ACKNOWLEDGED,
            by=by,
            operation=lambda: warning_service.acknowledge(warning_id, by),
        )

    @router.post(
        "/warnings/{warning_id}/silence",
        response_model=Envelope,
        summary="静默预警",
        description="将预警状态转换为 silenced；非法迁移返回 409。",
    )
    async def silence_warning(
        request: Request,
        warning_id: str,
        by: str | None = Query(None, description="操作人标识"),
    ) -> Envelope:
        """静默预警。"""
        return _transition(
            request,
            warning_id,
            action=AuditAction.WARNING_SILENCE,
            target=WarningStatus.SILENCED,
            by=by,
            operation=lambda: warning_service.silence(warning_id),
        )

    @router.post(
        "/warnings/{warning_id}/resolve",
        response_model=Envelope,
        summary="解决预警",
        description="将预警状态转换为 resolved；非法迁移返回 409。",
    )
    async def resolve_warning(
        request: Request,
        warning_id: str,
        by: str | None = Query(None, description="操作人标识"),
    ) -> Envelope:
        """解决预警。"""
        return _transition(
            request,
            warning_id,
            action=AuditAction.WARNING_RESOLVE,
            target=WarningStatus.RESOLVED,
            by=by,
            operation=lambda: warning_service.resolve(warning_id),
        )

    @router.post(
        "/warnings/{warning_id}/reactivate",
        response_model=Envelope,
        summary="重新激活预警",
        description="将预警状态从 resolved 转换为 active（重新触发）；非法迁移返回 409。",
    )
    async def reactivate_warning(
        request: Request,
        warning_id: str,
        by: str | None = Query(None, description="操作人标识"),
    ) -> Envelope:
        """重新激活预警。"""
        return _transition(
            request,
            warning_id,
            action=AuditAction.WARNING_REACTIVATE,
            target=WarningStatus.ACTIVE,
            by=by,
            operation=lambda: warning_service.reactivate(warning_id),
        )

    @router.post(
        "/warnings/{warning_id}/feedback",
        response_model=Envelope,
        summary="添加评估反馈",
        description="为预警添加评估反馈内容。",
    )
    async def add_feedback(
        request: Request,
        warning_id: str,
        content: str = Query(..., description="反馈内容，至少 1 个非空字符"),
        by: str = Query(..., description="反馈人标识"),
    ) -> Envelope:
        """添加评估反馈。"""
        try:
            warning = warning_service.add_feedback(warning_id, content, by)
        except ValueError as exc:
            _record(
                request,
                AuditAction.WARNING_FEEDBACK,
                warning_id,
                AuditResult.FAILURE,
                {"reason": str(exc), "actor": _actor(request, by)},
            )
            return Envelope.failure(ErrorCode.BAD_REQUEST, str(exc))

        if warning is None:
            _record(
                request,
                AuditAction.WARNING_FEEDBACK,
                warning_id,
                AuditResult.FAILURE,
                {"reason": "not_found", "actor": _actor(request, by)},
            )
            return Envelope.failure(ErrorCode.NOT_FOUND, f"预警不存在：{warning_id}")

        _record(
            request,
            AuditAction.WARNING_FEEDBACK,
            warning_id,
            AuditResult.SUCCESS,
            {"actor": _actor(request, by), "from_status": warning.status.value},
        )
        _LOGGER.info("预警已添加反馈：%s by %s", warning_id, by)
        return Envelope.success(_serialize(warning))

    @router.put(
        "/warnings/{warning_id}/handle",
        response_model=Envelope,
        summary="处理预警（契约）",
        description="action ∈ acknowledge/resolve/silence；非法动作 409，不存在 404。",
    )
    async def handle_warning(
        request: Request,
        warning_id: str,
        body: WarningHandleRequest,
    ) -> Envelope:
        """按动作复用既有状态迁移与审计逻辑。"""
        resolved = _HANDLE_ACTIONS.get(body.action)
        if resolved is None:
            raise AppError(
                ErrorCode.CONFLICT,
                f"非法处理动作：{body.action}，可选 acknowledge/resolve/silence",
            )
        audit_action, target = resolved
        operator = body.operator.strip() or _actor(request)
        comment = body.comment.strip()

        def _operate() -> WarningRecord | None:
            """按动作调用预警服务的状态迁移方法。"""
            if body.action == "acknowledge":
                return warning_service.acknowledge(warning_id, operator)
            if body.action == "resolve":
                return warning_service.resolve(warning_id)
            return warning_service.silence(warning_id)

        return _transition(
            request,
            warning_id,
            action=audit_action,
            target=target,
            by=operator,
            operation=_operate,
            extra_detail={"action": body.action, "comment": comment},
            raise_on_missing=True,
        )
