"""业务数据 API 路由（演示仿真数据）。

数据来源：基于 IAEA PRIS / NRC RIS / EPRI 公开技术文档典型参数范围
构造的仿真数据，非真实运行数据，仅用于系统功能演示与测试验证。

写操作（报告生成、预警确认/解决）在演示环境未启用，统一返回 403 并
提示“只读演示数据”，避免前端出现“假成功”。
"""

from __future__ import annotations

import html
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Query
from starlette.concurrency import run_in_threadpool

from nom.api.routes.reports_export import register_report_export_routes
from nom.api.schemas.envelope import Envelope
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.demo_data import (
    DEMO_DEVICES,
    DEMO_HEALTH_DISTRIBUTION,
    DEMO_OVERVIEW,
    DEMO_REPORTS,
    DEMO_TREND,
    DEMO_WARNING_STATS,
    DEMO_WARNINGS,
    demo_diagnosis_detail,
    demo_equipment_detail,
)
from nom.application.diagnosis_demo import find_record, record_detail_extra
from nom.application.errors import AppError, ErrorCode
from nom.application.report_export import ReportRow, query_reports
from nom.application.self_check import CheckReport
from nom.ports.clock import Clock
from nom.ports.platform import Platform

__all__ = ["create_data_router"]

_READONLY_MESSAGE = "演示环境为只读仿真数据，该操作未启用"


def _analysis_payload() -> dict[str, Any]:
    """分析与节能概览数据（与首页同源，避免两套口径）。"""
    return {
        "totalEquipment": len(DEMO_DEVICES),
        "runningEquipment": sum(1 for d in DEMO_DEVICES if d["status"] == "运行中"),
        "avgHealth": DEMO_OVERVIEW["avgHealth"],
        "healthDistribution": DEMO_HEALTH_DISTRIBUTION,
        "trend": DEMO_TREND,
        "devices": DEMO_DEVICES,
        "energy": None,
        "carbon": None,
        "dataSource": "simulated",
    }


def _report_dict(row: ReportRow) -> dict[str, Any]:
    """把只读报告行转为 API 字段（camelCase 与页面一致）。"""
    return {
        "id": row.report_id,
        "title": row.title,
        "type": row.report_type,
        "equipmentId": row.equipment_id or None,
        "period": row.period,
        "createdAt": row.created_at,
        "author": row.author,
        "status": row.status,
        "dataSource": "simulated",
    }


def _report_preview(report: dict[str, Any]) -> str:
    """由报告元数据生成只读预览 HTML（不编造正文内容）。"""
    rows = [
        ("报告编号", report.get("id", "-")),
        ("报告类型", report.get("type", "-")),
        ("统计期间", report.get("period", "-")),
        ("生成时间", report.get("createdAt", "-")),
        ("生成人", report.get("author", "-")),
        ("状态", report.get("status", "-")),
    ]
    body = "".join(
        f"<tr><th>{html.escape(str(label))}</th><td>{html.escape(str(value))}</td></tr>"
        for label, value in rows
    )
    return (
        f"<h4>{html.escape(str(report.get('title', '报告')))}</h4>"
        f'<table class="report-meta"><tbody>{body}</tbody></table>'
        '<p class="text-muted">当前为演示数据，报告正文未接入生成服务。</p>'
    )


def create_data_router(
    *,
    settings: Settings | None = None,
    platform: Platform | None = None,
    collect: Callable[[], CheckReport] | None = None,
    audit: AuditService | None = None,
    clock: Clock | None = None,
) -> APIRouter:
    """创建业务数据路由（演示仿真数据）。"""
    router = APIRouter(tags=["业务数据"], prefix="/api")

    # ------------------------------------------------------------------
    # Dashboard 相关
    # ------------------------------------------------------------------

    @router.get("/dashboard/overview", response_model=Envelope, summary="首页概览")
    async def dashboard_overview() -> Envelope:
        return Envelope.success(data=DEMO_OVERVIEW, message="成功")

    @router.get("/dashboard/attention", response_model=Envelope, summary="关注设备")
    async def dashboard_attention() -> Envelope:
        """Top-N 关注设备（按健康分升序）。"""
        sorted_devs = sorted(DEMO_DEVICES, key=lambda d: d["healthScore"])
        return Envelope.success(data={"devices": sorted_devs[:5]}, message="成功")

    # ------------------------------------------------------------------
    # Equipment 相关
    # ------------------------------------------------------------------

    @router.get("/equipment/top", response_model=Envelope, summary="Top-N 设备")
    async def equipment_top() -> Envelope:
        sorted_devs = sorted(DEMO_DEVICES, key=lambda d: d["healthScore"])
        return Envelope.success(data=sorted_devs[:5], message="成功")

    @router.get("/equipment", response_model=Envelope, summary="设备列表")
    async def equipment_list() -> Envelope:
        return Envelope.success(
            data={"items": DEMO_DEVICES, "total": len(DEMO_DEVICES), "page": 1, "page_size": 20},
            message="成功",
        )

    @router.get("/equipment/{equipment_id}", response_model=Envelope, summary="设备详情")
    async def equipment_detail(equipment_id: str) -> Envelope:
        detail = demo_equipment_detail(equipment_id)
        if detail is None:
            return Envelope.failure(code=ErrorCode.NOT_FOUND, message="设备不存在")
        return Envelope.success(data=detail, message="成功")

    # ------------------------------------------------------------------
    # Health 相关
    # ------------------------------------------------------------------

    @router.get("/health/distribution", response_model=Envelope, summary="健康分布")
    async def health_distribution() -> Envelope:
        return Envelope.success(data=DEMO_HEALTH_DISTRIBUTION, message="成功")

    @router.get("/health/trend", response_model=Envelope, summary="健康趋势")
    async def health_trend() -> Envelope:
        return Envelope.success(data=DEMO_TREND, message="成功")

    # ------------------------------------------------------------------
    # Warning 相关
    # ------------------------------------------------------------------

    @router.get("/warning/stats", response_model=Envelope, summary="预警统计")
    async def warning_stats() -> Envelope:
        return Envelope.success(data=DEMO_WARNING_STATS, message="成功")

    # 预警列表由 ``warnings_query`` 真实实现（G15），此处不再保留演示列表，
    # 避免先注册的 stub 遮蔽真实端点导致页面操作 404。

    # 预警确认/解决写操作由 ``warnings_actions`` 真实实现，此处不再保留
    # “只读演示数据”占位路由，避免遮蔽真实端点（G15）。

    # ------------------------------------------------------------------
    # Diagnosis 相关
    # ------------------------------------------------------------------

    @router.get("/diagnosis/{diagnosis_id}", response_model=Envelope, summary="诊断详情")
    async def diagnosis_detail(diagnosis_id: str) -> Envelope:
        detail = demo_diagnosis_detail(diagnosis_id)
        if detail is None:
            return Envelope.failure(code=ErrorCode.NOT_FOUND, message="诊断不存在")
        record = find_record(diagnosis_id)
        if record is not None:
            detail = {
                **detail,
                "id": record.id,
                "equipmentId": record.equipment_id,
                "equipmentName": record.equipment_name,
                "createdAt": record.created_at.isoformat(),
            }
        # 契约补充字段：贡献度与相似案例；不改动既有字段。
        payload = {**detail, **record_detail_extra(diagnosis_id)}
        return Envelope.success(data=payload, message="成功")

    # ------------------------------------------------------------------
    # Analysis 相关
    # ------------------------------------------------------------------

    @router.get("/analysis/summary", response_model=Envelope, summary="分析概览")
    async def analysis_summary() -> Envelope:
        return Envelope.success(data=_analysis_payload(), message="成功")

    @router.get("/analysis", response_model=Envelope, summary="分析概览（兼容别名）")
    async def analysis_alias() -> Envelope:
        """兼容旧前端路径，返回与 ``/analysis/summary`` 相同的数据。"""
        return Envelope.success(data=_analysis_payload(), message="成功")

    # ------------------------------------------------------------------
    # Reports 相关
    # ------------------------------------------------------------------

    @router.get("/reports", response_model=Envelope, summary="报告列表（支持时间/设备过滤）")
    async def reports_list(
        start: str | None = Query(None, description="起始时间（含），ISO8601 或 YYYY-MM-DD"),
        end: str | None = Query(None, description="结束时间（含）"),
        equipment_id: str | None = Query(None, description="设备编号"),
        report_type: str | None = Query(None, description="报告类型"),
    ) -> Envelope:
        """历史查询：复用既有报告数据源，仅做只读过滤。"""
        try:
            rows = query_reports(
                DEMO_REPORTS,
                start=start,
                end=end,
                equipment_id=equipment_id,
                report_type=report_type,
            )
        except ValueError as exc:
            return Envelope.failure(ErrorCode.BAD_REQUEST, str(exc))
        return Envelope.success(
            data={
                "items": [_report_dict(row) for row in rows],
                "total": len(rows),
                "page": 1,
                "page_size": 20,
                "filters": {
                    "start": start,
                    "end": end,
                    "equipment_id": equipment_id,
                    "type": report_type,
                },
            },
            message="成功",
        )

    @router.post("/reports/generate", response_model=Envelope, summary="生成报告")
    async def reports_generate() -> Envelope:
        """演示环境只读：报告生成服务未接入。"""
        raise AppError(ErrorCode.FORBIDDEN, _READONLY_MESSAGE)

    @router.get("/reports/{report_id}", response_model=Envelope, summary="报告详情")
    async def report_detail(report_id: str) -> Envelope:
        for report in DEMO_REPORTS:
            if report["id"] == report_id:
                return Envelope.success(
                    data={**report, "contentHtml": _report_preview(report)},
                    message="成功",
                )
        return Envelope.failure(code=ErrorCode.NOT_FOUND, message="报告不存在")

    # 报告导出/打印（F-REP-01/02）：复用本路由组，POST 导出并写审计。
    register_report_export_routes(router, audit=audit, clock=clock)

    # ------------------------------------------------------------------
    # 自检明细（与 --check 共用同一 collect 实现，C-OBS-07）
    # ------------------------------------------------------------------

    @router.get("/self-check", response_model=Envelope, summary="自检明细")
    async def self_check() -> Envelope:
        report = await run_in_threadpool(collect) if collect is not None else CheckReport(items=())
        checks = [
            {
                "name": item.name,
                "status": "ok" if item.ok else "fail",
                "message": item.detail,
            }
            for item in report.items
        ]
        payload = {
            "status": "ok" if report.ok else "degraded",
            "checks": checks,
            "platform": {
                "version": settings.app.version if settings is not None else "-",
                "os": platform.os_tag() if platform is not None else "-",
                "arch": platform.arch() if platform is not None else "-",
                "storage": "SQLite (WAL) + Parquet/DuckDB",
            },
            "catalog": {
                "equipmentCount": len(DEMO_DEVICES),
                "warningCount": len(DEMO_WARNINGS),
                "dataPoints": sum(len(d.get("sensors", [])) for d in DEMO_DEVICES),
                "dataSource": "simulated",
            },
        }
        return Envelope.success(data=payload, message="成功")

    return router
