"""预警查询与统计端点（F-WARN-02）。

从 ``warnings.py`` 拆出，保持单文件规模可控；由 ``create_warnings_router``
统一注册到同一 router，外部挂载方式不变。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from nom.adapters.warning_repository_ext import (
    SummaryBucket,
    WarningClassification,
    WarningEvaluation,
    WarningRepositoryExt,
    WarningSummary,
)
from nom.api.schemas.envelope import Envelope
from nom.application.warning_service import WarningService
from nom.domain.warning import WarningStatus

__all__ = ["register_query_routes"]


def _serialize_warning(warning: Any) -> dict[str, Any]:
    """把领域预警记录转换为前端契约字段（G15：列表与动作同一口径）。"""
    created_at = getattr(warning, "created_at", None)
    severity = str(getattr(warning, "severity", ""))
    message = str(getattr(warning, "message", ""))
    status = getattr(warning, "status", "")
    return {
        "id": warning.id,
        "equipmentId": warning.equipment_id,
        "equipmentName": warning.equipment_id,
        "sensorId": warning.sensor_id,
        "type": warning.type,
        "level": severity,
        "severity": severity,
        "title": message,
        "message": message,
        "status": getattr(status, "value", status),
        "raisedAt": created_at.isoformat() if created_at is not None else None,
    }


def register_query_routes(
    router: APIRouter,
    *,
    warning_service: WarningService,
    repo_ext: WarningRepositoryExt,
) -> None:
    """注册预警只读查询与统计端点。"""

    @router.get(
        "/warnings",
        response_model=Envelope,
        summary="查询所有预警",
        description="查询所有预警，可按状态/严重性过滤。",
    )
    async def list_warnings(
        status: str | None = Query(
            None, description="状态过滤：active/acknowledged/silenced/resolved"
        ),
        severity: str | None = Query(None, description="严重性过滤：critical/major/minor/info"),
    ) -> Envelope:
        """查询所有预警。"""
        if status:
            try:
                status_enum = WarningStatus(status)
                warnings = warning_service.get_by_status(status_enum)
            except ValueError as exc:
                return Envelope.failure(code=422, message=f"无效的状态：{exc}")
        elif severity:
            warnings = warning_service.get_by_severity(severity)
        else:
            warnings = warning_service.get_all()

        payload = {
            "items": [_serialize_warning(w) for w in warnings],
            "total": len(warnings),
        }
        return Envelope.success(payload)

    @router.get(
        "/warnings/active",
        response_model=Envelope,
        summary="查询活跃预警",
        description="查询所有 ACTIVE 状态的预警。",
    )
    async def list_active_warnings() -> Envelope:
        """查询活跃预警。"""
        warnings = warning_service.get_active()
        payload = {
            "warnings": [w.id for w in warnings],
            "count": len(warnings),
        }
        return Envelope.success(payload)

    @router.get(
        "/warnings/{warning_id}",
        response_model=Envelope,
        summary="查询单个预警",
        description="按 ID 查询预警详情。",
    )
    async def get_warning(warning_id: str) -> Envelope:
        """查询单个预警。"""
        warning = warning_service.get(warning_id)
        if warning is None:
            return Envelope.failure(code=404, message=f"预警不存在：{warning_id}")

        payload = {
            "id": warning.id,
            "equipment_id": warning.equipment_id,
            "sensor_id": warning.sensor_id,
            "type": warning.type,
            "severity": warning.severity,
            "message": warning.message,
            "status": warning.status.value,
            "created_at": warning.created_at.isoformat() if warning.created_at else None,
            "acknowledged_at": warning.acknowledged_at.isoformat()
            if warning.acknowledged_at
            else None,
            "acknowledged_by": warning.acknowledged_by,
            "feedback": warning.feedback,
            "feedback_at": warning.feedback_at.isoformat() if warning.feedback_at else None,
            "feedback_by": warning.feedback_by,
        }
        return Envelope.success(payload)

    @router.get(
        "/warnings/stats/summary",
        response_model=Envelope,
        summary="预警汇总统计",
        description="生成预警汇总，含按状态/严重性/类型的统计。",
    )
    async def get_summary() -> Envelope:
        """生成预警汇总。"""
        summary = warning_service.get_summary()
        payload = {
            "generated_at": summary.generated_at.isoformat(),
            "total_count": summary.total_count,
            "active_count": summary.active_count,
            "acknowledged_count": summary.acknowledged_count,
            "resolved_count": summary.resolved_count,
            "silenced_count": summary.silenced_count,
            "by_status": summary.by_status,
            "by_severity": summary.by_severity,
            "by_type": summary.by_type,
        }
        return Envelope.success(payload)

    @router.get(
        "/warnings/stats/evaluate",
        response_model=Envelope,
        summary="预警评估反馈",
        description="评估预警反馈质量：反馈率、平均反馈字数。",
    )
    async def evaluate_feedback(
        period_hours: int | None = Query(
            None,
            ge=1,
            le=8760,
            description="评估窗口（小时），None 表示全量",
        ),
    ) -> Envelope:
        """评估预警反馈质量。"""
        evaluation = warning_service.evaluate_feedback(period_hours)
        payload = {
            "generated_at": evaluation.generated_at.isoformat(),
            "period_hours": evaluation.period_hours,
            "total_warnings": evaluation.total_warnings,
            "resolved_count": evaluation.resolved_count,
            "with_feedback_count": evaluation.with_feedback_count,
            "feedback_rate": evaluation.feedback_rate,
            "average_feedback_words": evaluation.average_feedback_words,
        }
        return Envelope.success(payload)

    @router.get(
        "/warnings/summary",
        response_model=Envelope,
        summary="预警定期汇总",
        description=(
            "按设备/故障模式/等级/时间段汇总预警。\n"
            "维度可选：equipment / fault_mode / level\n"
            "时间桶可选：hourly / daily / weekly / monthly"
        ),
    )
    async def summary_warnings(
        dimension: str = Query(
            "equipment",
            description="汇总维度",
            examples=["equipment", "fault_mode", "level"],
        ),
        bucket: str = Query(
            "daily",
            description="时间桶",
            examples=["hourly", "daily", "weekly", "monthly"],
        ),
        hours_back: int = Query(
            168,
            ge=1,
            le=8760,
            description="回溯小时数（默认 168 = 7 天）",
        ),
    ) -> Envelope:
        try:
            bucket_enum = SummaryBucket(bucket)
        except ValueError:
            return Envelope.failure(
                code=422,
                message=f"无效的时间桶：{bucket}，可选：{[b.value for b in SummaryBucket]}",
            )

        try:
            summary: WarningSummary = repo_ext.summarize_by_dimension(
                dimension=dimension,
                bucket=bucket_enum,
                hours_back=hours_back,
            )
        except ValueError as exc:
            return Envelope.failure(code=422, message=str(exc))

        payload: dict[str, Any] = {
            "generated_at": summary.generated_at.isoformat(),
            "bucket": summary.bucket.value,
            "dimension": summary.dimension,
            "rows": [
                {
                    "dimension": r.dimension,
                    "bucket": r.bucket,
                    "active": r.active_count,
                    "acknowledged": r.acknowledged_count,
                    "resolved": r.resolved_count,
                    "total": r.total_count,
                }
                for r in summary.rows
            ],
            "total_rows": len(summary.rows),
        }
        return Envelope.success(payload)

    @router.get(
        "/warnings/classify",
        response_model=Envelope,
        summary="预警分类管理",
        description=("按严重性/类型/状态分类预警。\n可选：severity / type / status"),
    )
    async def classify_warnings(
        category_by: str = Query(
            "severity",
            description="分类维度",
            examples=["severity", "type", "status"],
        ),
    ) -> Envelope:
        try:
            classification: WarningClassification = repo_ext.classify_by(category_by)
        except ValueError as exc:
            return Envelope.failure(code=422, message=str(exc))

        payload: dict[str, Any] = {
            "generated_at": classification.generated_at.isoformat(),
            "category_by": classification.category_by,
            "rows": [
                {
                    "category": r.category,
                    "category_value": r.category_value,
                    "count": r.count,
                    "active": r.active_count,
                    "percentage": r.percentage,
                }
                for r in classification.rows
            ],
            "total_rows": len(classification.rows),
        }
        return Envelope.success(payload)

    @router.get(
        "/warnings/evaluate",
        response_model=Envelope,
        summary="预警评估反馈",
        description=("评估预警质量：准确率、误报率、漏报率。\n可按时间段/规则版本/模型版本过滤。"),
    )
    async def evaluate_warnings(
        period_hours: int | None = Query(
            None,
            ge=1,
            le=8760,
            description="评估窗口（小时），None 表示全量",
        ),
        rule_version: str | None = Query(
            None,
            description="按规则版本过滤",
        ),
        model_version: str | None = Query(
            None,
            description="按模型版本过滤（模糊匹配 rule_version）",
        ),
    ) -> Envelope:
        evaluation: WarningEvaluation = repo_ext.evaluate(
            period_hours=period_hours,
            rule_version=rule_version,
            model_version=model_version,
        )
        m = evaluation.metrics
        payload: dict[str, Any] = {
            "generated_at": evaluation.generated_at.isoformat(),
            "period_start": (
                evaluation.period_start.isoformat() if evaluation.period_start else None
            ),
            "period_end": (evaluation.period_end.isoformat() if evaluation.period_end else None),
            "rule_version": evaluation.rule_version,
            "model_version": evaluation.model_version,
            "metrics": {
                "accuracy": round(m.accuracy, 4),
                "false_positive_rate": round(m.false_positive_rate, 4),
                "false_negative_rate": round(m.false_negative_rate, 4),
                "precision": round(m.precision, 4),
                "recall": round(m.recall, 4),
                "total_warnings": m.total_warnings,
                "resolved": m.resolved_count,
                "valid_resolutions": m.valid_resolutions,
                "false_positives": m.false_positives,
                "false_negatives": m.false_negatives,
            },
        }
        return Envelope.success(payload)
