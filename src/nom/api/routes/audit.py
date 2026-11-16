"""审计查询与导出路由（G06、F-SYS-09、GB/T 46129 7.1.3/7.5.6）。

- 查询为只读，不写审计，避免查询本身污染哈希链；
- 导出动作本身写 ``audit_export`` 审计；审计不可用（队列满/未注入）时拒绝导出；
- 仅管理员可访问（``domain.authz`` 映射为 ``AUDIT_READ``）。
"""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime

from fastapi import APIRouter, Cookie, Query, Request, Response

from nom.api.csrf import CSRF_COOKIE, verify_csrf
from nom.api.schemas.audit import AuditEntryPayload, AuditExportRequest, AuditPageData
from nom.api.schemas.envelope import Envelope
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.domain.audit import AuditAction, AuditEntry, AuditResult
from nom.ports.audit import AuditFilter, AuditQueryReader

__all__ = ["create_audit_router"]

#: 导出行数上限（防止单次导出拖垮进程；超出时只导出最近 N 条）。
_EXPORT_LIMIT = 10_000
_CSV_HEADER = (
    "id",
    "ts",
    "actor",
    "role",
    "action",
    "target_type",
    "target_id",
    "result",
    "request_id",
    "detail_json",
)


def _parse_ts(value: str | None, field: str) -> str | None:
    """校验并规范化 ISO8601 时间；空值返回 ``None``。"""
    if value is None or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise AppError(ErrorCode.BAD_REQUEST, f"{field} 必须是 ISO8601 时间") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.isoformat()


def _filters(
    *,
    start: str | None,
    end: str | None,
    actor: str | None,
    action: str | None,
    result: str | None,
) -> AuditFilter:
    """构造过滤条件。"""
    return AuditFilter(
        start_ts=_parse_ts(start, "start"),
        end_ts=_parse_ts(end, "end"),
        actor=actor or None,
        action=action or None,
        result=result or None,
    )


def _entry_payload(entry: AuditEntry) -> AuditEntryPayload:
    """把领域记录转换为前端契约模型。"""
    return AuditEntryPayload(
        id=entry.id,
        ts=entry.ts,
        actor=entry.actor,
        role=entry.role,
        action=entry.action,
        targetType=entry.target_type,
        targetId=entry.target_id,
        result=entry.result,
        requestId=entry.request_id,
        detailJson=entry.detail_json,
        prevHash=entry.prev_hash,
        hash=entry.hash,
    )


def _csv_safe(value: object) -> str:
    """防 CSV 公式注入：以危险字符开头的字段前置单引号。"""
    text = str(value)
    return f"'{text}" if text[:1] in {"=", "+", "-", "@"} else text


def _collect_entries(reader: AuditQueryReader, filters: AuditFilter) -> list[AuditEntry]:
    """分页拉取导出数据，最多 ``_EXPORT_LIMIT`` 条。"""
    collected: list[AuditEntry] = []
    page = 1
    page_size = 200
    while len(collected) < _EXPORT_LIMIT:
        rows, total = reader.query(page=page, page_size=page_size, filters=filters)
        collected.extend(rows)
        if not rows or len(collected) >= total:
            break
        page += 1
    return collected[:_EXPORT_LIMIT]


def create_audit_router(
    *,
    settings: Settings,
    reader: AuditQueryReader,
    audit: AuditService | None = None,
) -> APIRouter:
    """创建审计查询与导出路由。"""
    router = APIRouter(tags=["审计"])

    @router.get("/audit", response_model=Envelope, summary="审计日志分页查询")
    async def list_audit(
        request: Request,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=200, alias="pageSize"),
        start: str | None = Query(default=None),
        end: str | None = Query(default=None),
        actor: str | None = Query(default=None),
        action: str | None = Query(default=None),
        result: str | None = Query(default=None),
    ) -> Envelope:
        """按时间范围、操作人、动作与结果过滤；按 id 倒序分页。"""
        if getattr(request.state, "role", "") != "admin":
            raise AppError(ErrorCode.FORBIDDEN, "无权限")
        rows, total = reader.query(
            page=page,
            page_size=page_size,
            filters=_filters(start=start, end=end, actor=actor, action=action, result=result),
        )
        data = AuditPageData(
            items=[_entry_payload(entry) for entry in rows],
            total=total,
            page=page,
            pageSize=page_size,
        )
        return Envelope.success(data=data)

    @router.post("/audit/export", summary="导出审计日志 CSV")
    async def export_audit(
        request: Request,
        body: AuditExportRequest,
        csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    ) -> Response:
        """按过滤条件导出 CSV，并写导出审计。"""
        verify_csrf(request, settings, csrf_cookie)
        actor = str(getattr(request.state, "username", "") or "")
        role = str(getattr(request.state, "role", "") or "")
        if role != "admin" or not actor:
            raise AppError(ErrorCode.FORBIDDEN, "无权限")
        audit_filter = _filters(
            start=body.start,
            end=body.end,
            actor=body.actor,
            action=body.action,
            result=body.result,
        )
        entries = _collect_entries(reader, audit_filter)
        if audit is None:
            raise AppError(ErrorCode.UNAVAILABLE, "审计写入不可用，拒绝导出")

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(_CSV_HEADER)
        for entry in entries:
            writer.writerow(
                [
                    entry.id,
                    _csv_safe(entry.ts),
                    _csv_safe(entry.actor),
                    _csv_safe(entry.role),
                    _csv_safe(entry.action),
                    _csv_safe(entry.target_type),
                    _csv_safe(entry.target_id),
                    _csv_safe(entry.result),
                    _csv_safe(entry.request_id),
                    _csv_safe(entry.detail_json),
                ]
            )
        audit.record(
            action=AuditAction.AUDIT_EXPORT,
            actor=actor,
            role=role,
            target_type="audit",
            target_id="csv",
            result=AuditResult.SUCCESS,
            detail_json=json.dumps(
                {
                    "count": len(entries),
                    "start": audit_filter.start_ts,
                    "end": audit_filter.end_ts,
                    "actor": audit_filter.actor,
                    "action": audit_filter.action,
                    "result": audit_filter.result,
                },
                ensure_ascii=False,
            ),
        )
        filename = "audit-export.csv"
        return Response(
            content="\ufeff" + buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/audit/{entry_id}", response_model=Envelope, summary="审计记录详情")
    async def get_audit(request: Request, entry_id: int) -> Envelope:
        """按 id 返回单条审计记录。"""
        if getattr(request.state, "role", "") != "admin":
            raise AppError(ErrorCode.FORBIDDEN, "无权限")
        entry = reader.get_entry(entry_id)
        if entry is None:
            raise AppError(ErrorCode.NOT_FOUND, "审计记录不存在")
        return Envelope.success(data=_entry_payload(entry))

    return router
