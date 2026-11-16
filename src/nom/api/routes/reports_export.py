"""报告导出与打印端点（F-REP-01/02、GB/T 46129—2025 7.5.6）。

在既有 ``/api/reports`` 路由组内扩展，不新增加载入口。约束：
- Q-03 未决，导出按 POST 实现（§风险与待确认）；
- PDF 依赖未锁定，返回 400 并引导使用打印友好 HTML，不伪造 PDF；
- 每次文件导出写 ``AuditAction.EXPORT``，审计失败则不出文件；
- 水印包含导出人、导出时间、request_id、数据范围。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, Response

from nom.api.schemas.report_export import ReportExportRequest
from nom.application.audit_service import AuditService
from nom.application.context import REQUEST_ID_HEADER
from nom.application.demo_data import DEMO_REPORTS
from nom.application.errors import AppError, ErrorCode
from nom.application.report_export import (
    ExportWatermark,
    ReportRow,
    build_scope,
    query_reports,
    render_print_html,
    to_csv,
    to_docx,
)
from nom.domain.audit import AuditAction, AuditResult
from nom.ports.clock import Clock

__all__ = ["register_report_export_routes"]

_LOGGER = logging.getLogger("nom.api.routes.reports_export")

_FORMATS = {
    "csv": ("text/csv; charset=utf-8", "report-export.csv"),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "report-export.docx",
    ),
    "html": ("text/html; charset=utf-8", "report-export.html"),
}
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def _request_id(request: Request) -> str:
    """取追踪 ID，优先中间件写入的 ``request.state``。"""
    value = getattr(request.state, "request_id", "")
    return str(value) if value else request.headers.get(REQUEST_ID_HEADER, "")


def _actor(request: Request) -> tuple[str, str]:
    """返回审计操作人与角色（未认证时按 anonymous 记录）。"""
    actor = str(getattr(request.state, "username", "") or "anonymous")
    role = str(getattr(request.state, "role", "") or "anonymous")
    return actor, role


def _resolve_audit(request: Request, injected: AuditService | None) -> AuditService | None:
    """优先显式注入，其次应用状态；均缺失时跳过审计（仅演示/测试环境）。"""
    if injected is not None:
        return injected
    return getattr(request.app.state, "audit", None)


def _resolve_clock(request: Request, injected: Clock | None) -> Clock:
    """优先显式注入，其次应用状态；规范路径由 app 装配注入。"""
    clock = injected or getattr(request.app.state, "clock", None)
    if clock is None:
        from nom.adapters.clock_system import SystemClock

        clock = SystemClock()
    return clock


def _watermark(
    request: Request,
    clock: Clock,
    *,
    rows: list[ReportRow],
    start: str | None,
    end: str | None,
    equipment_id: str | None,
    report_type: str | None,
) -> ExportWatermark:
    """构造导出水印。"""
    actor, _ = _actor(request)
    return ExportWatermark(
        exported_by=actor,
        exported_at=clock.now_utc().isoformat(),
        request_id=_request_id(request),
        data_scope=build_scope(
            rows,
            start=start,
            end=end,
            equipment_id=equipment_id,
            report_type=report_type,
        ),
    )


def _record_export(
    request: Request,
    audit: AuditService | None,
    *,
    fmt: str,
    target_id: str,
    watermark: ExportWatermark,
    payload: bytes,
    row_count: int,
) -> None:
    """写导出审计；审计写入失败向上抛出，避免产生无留痕文件。"""
    if audit is None:
        _LOGGER.warning("未注入审计服务，导出未留痕：format=%s target=%s", fmt, target_id)
        return
    actor, role = _actor(request)
    detail = {
        "format": fmt,
        "row_count": row_count,
        "report_id": target_id,
        "data_scope": watermark.data_scope,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "request_id": watermark.request_id,
    }
    audit.record(
        action=AuditAction.EXPORT,
        actor=actor,
        role=role,
        target_type="report_export",
        target_id=target_id,
        result=AuditResult.SUCCESS,
        detail_json=json.dumps(detail, ensure_ascii=False),
        request_id=watermark.request_id,
    )


def _build_payload(
    fmt: str,
    rows: list[ReportRow],
    watermark: ExportWatermark,
) -> tuple[bytes, str, str]:
    """按格式生成文件内容，返回 ``(payload, media_type, base_name)``。"""
    if fmt == "csv":
        return to_csv(rows, watermark), *_FORMATS["csv"]
    if fmt == "docx":
        return to_docx(rows, watermark), *_FORMATS["docx"]
    if fmt == "html":
        text = render_print_html(rows, watermark)
        return text.encode("utf-8"), *_FORMATS["html"]
    raise AppError(
        ErrorCode.BAD_REQUEST,
        "PDF 生成未落地（依赖未锁定）；请使用 format=html 打印或导出 CSV/Word",
    )


def _file_name(base: str, report_id: str | None) -> str:
    """生成 ASCII 文件名；单报告导出带编号。"""
    if not report_id:
        return base
    stem, _, suffix = base.rpartition(".")
    safe = _SAFE_NAME.sub("-", report_id).strip("-") or "report"
    return f"{stem}-{safe}.{suffix}"


def _select_rows(
    *,
    report_ids: list[str],
    equipment_id: str | None,
    report_type: str | None,
    start: str | None,
    end: str | None,
) -> list[ReportRow]:
    """执行只读查询，并在指定编号时做交集过滤。"""
    rows = query_reports(
        DEMO_REPORTS,
        start=start,
        end=end,
        equipment_id=equipment_id,
        report_type=report_type,
    )
    if report_ids:
        wanted = set(report_ids)
        rows = [row for row in rows if row.report_id in wanted]
    return rows


def register_report_export_routes(
    router: APIRouter,
    *,
    audit: AuditService | None = None,
    clock: Clock | None = None,
) -> None:
    """在既有路由上注册导出与打印端点。"""

    @router.post("/reports/export", summary="批量导出报告")
    async def export_reports(request: Request, body: ReportExportRequest) -> Response:
        """按时间/设备/类型/编号批量导出，写审计并附水印。"""
        try:
            rows = _select_rows(
                report_ids=body.report_ids,
                equipment_id=body.equipment_id,
                report_type=body.report_type,
                start=body.start,
                end=body.end,
            )
        except ValueError as exc:
            raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc

        fmt = body.format
        watermark = _watermark(
            request,
            _resolve_clock(request, clock),
            rows=rows,
            start=body.start,
            end=body.end,
            equipment_id=body.equipment_id,
            report_type=body.report_type,
        )
        payload, media_type, base_name = _build_payload(fmt, rows, watermark)
        _record_export(
            request,
            _resolve_audit(request, audit),
            fmt=fmt,
            target_id="batch",
            watermark=watermark,
            payload=payload,
            row_count=len(rows),
        )
        return Response(
            content=payload,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{base_name}"'},
        )

    @router.post("/reports/{report_id}/export", summary="导出单份报告")
    async def export_one_report(
        request: Request,
        report_id: str,
        format: str = Query("csv", description="csv|docx|html|pdf"),
    ) -> Response:
        """导出单份报告；报告不存在返回 404，PDF 未落地返回 400。"""
        try:
            rows = _select_rows(
                report_ids=[report_id],
                equipment_id=None,
                report_type=None,
                start=None,
                end=None,
            )
        except ValueError as exc:
            raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc
        if not rows:
            raise AppError(ErrorCode.NOT_FOUND, f"报告不存在：{report_id}")

        watermark = _watermark(
            request,
            _resolve_clock(request, clock),
            rows=rows,
            start=None,
            end=None,
            equipment_id=None,
            report_type=None,
        )
        payload, media_type, base_name = _build_payload(format, rows, watermark)
        _record_export(
            request,
            _resolve_audit(request, audit),
            fmt=format,
            target_id=report_id,
            watermark=watermark,
            payload=payload,
            row_count=len(rows),
        )
        return Response(
            content=payload,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{_file_name(base_name, report_id)}"'
            },
        )

    @router.get("/reports/print/view", response_class=HTMLResponse, summary="打印友好视图")
    async def print_view(
        request: Request,
        ids: str | None = Query(None, description="逗号分隔的报告编号"),
        equipment_id: str | None = Query(None, description="设备编号过滤"),
        report_type: str | None = Query(None, description="报告类型过滤"),
        start: str | None = Query(None, description="起始时间（含）"),
        end: str | None = Query(None, description="结束时间（含）"),
    ) -> HTMLResponse:
        """服务端完整渲染的打印视图，不依赖 JavaScript。"""
        report_ids = [item.strip() for item in (ids or "").split(",") if item.strip()]
        try:
            rows = _select_rows(
                report_ids=report_ids,
                equipment_id=equipment_id,
                report_type=report_type,
                start=start,
                end=end,
            )
        except ValueError as exc:
            raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc
        watermark = _watermark(
            request,
            _resolve_clock(request, clock),
            rows=rows,
            start=start,
            end=end,
            equipment_id=equipment_id,
            report_type=report_type,
        )
        return HTMLResponse(render_print_html(rows, watermark))
