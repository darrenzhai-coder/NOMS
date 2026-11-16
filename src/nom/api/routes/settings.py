"""平台配置读写路由（G17、F-SYS-01、GB/T 46129 7.5.4）。

仅管理员可访问（``domain.authz`` 映射为 ``CONFIG_WRITE``）。
保存流程：请求模型校验 → 应用服务领域校验 → 原子写 ``local.yaml``；
任一环节失败均返回 400 且不改变原值。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from fastapi import APIRouter, Cookie, Request

from nom.api.csrf import CSRF_COOKIE, verify_csrf
from nom.api.schemas.envelope import Envelope
from nom.api.schemas.settings import (
    DataSourcePayload,
    RetentionPayload,
    SettingsUpdateRequest,
    SettingsView,
    ThresholdPayload,
)
from nom.application.audit_service import AuditService
from nom.application.config import Settings
from nom.application.errors import AppError, ErrorCode
from nom.application.settings_service import (
    DataSourcePatch,
    DataSourceView,
    RetentionPatch,
    RetentionView,
    SettingsPatch,
    SettingsService,
    SettingsSnapshot,
    SettingsValidationError,
    ThresholdPatch,
    ThresholdView,
)
from nom.domain.audit import AuditAction, AuditResult

__all__ = ["create_settings_router"]


def _threshold_payload(view: ThresholdView) -> ThresholdPayload:
    """阈值视图 → 前端模型。"""
    return ThresholdPayload(
        confidenceHigh=view.confidence_high,
        confidenceLow=view.confidence_low,
        minValidSensors=view.min_valid_sensors,
        healthWeights={
            "anomaly": view.health_weights[0],
            "faultProb": view.health_weights[1],
            "lifeConsumed": view.health_weights[2],
            "rulLow": view.health_weights[3],
        },
        qualityJumpRateLimit=view.quality_jump_rate_limit,
        qualityFlatlinePoints=view.quality_flatline_points,
    )


def _retention_payload(view: RetentionView) -> RetentionPayload:
    """保留期视图 → 前端模型。"""
    return RetentionPayload(
        retentionDays=view.retention_days,
        refuelingCycleDays=view.refueling_cycle_days,
        timeSeriesDays=view.time_series_days,
        structuredDays=view.structured_days,
        unstructuredDays=view.unstructured_days,
        auditDays=view.audit_days,
    )


def _source_payload(view: DataSourceView) -> DataSourcePayload:
    """数据源视图 → 前端模型。"""
    return DataSourcePayload(
        name=view.name,
        type=view.type,
        endpoint=view.endpoint,
        pollIntervalMs=view.poll_interval_ms,
        timeoutSeconds=view.timeout_seconds,
        qualityFallback=view.quality_fallback,
    )


def _view(snapshot: SettingsSnapshot) -> SettingsView:
    """快照 → 前端模型。"""
    return SettingsView(
        thresholds=_threshold_payload(snapshot.thresholds),
        retention=_retention_payload(snapshot.retention),
        dataSources=[_source_payload(item) for item in snapshot.data_sources],
    )


def _to_patch(body: SettingsUpdateRequest) -> SettingsPatch:
    """请求模型 → 应用层补丁。"""
    thresholds = None
    if body.thresholds is not None:
        weights = body.thresholds.healthWeights
        thresholds = ThresholdPatch(
            confidence_high=body.thresholds.confidenceHigh,
            confidence_low=body.thresholds.confidenceLow,
            min_valid_sensors=body.thresholds.minValidSensors,
            health_weights=(
                weights.anomaly,
                weights.faultProb,
                weights.lifeConsumed,
                weights.rulLow,
            ),
            quality_jump_rate_limit=body.thresholds.qualityJumpRateLimit,
            quality_flatline_points=body.thresholds.qualityFlatlinePoints,
        )
    retention = None
    if body.retention is not None:
        retention = RetentionPatch(
            retention_days=body.retention.retentionDays,
            time_series_days=body.retention.timeSeriesDays,
            structured_days=body.retention.structuredDays,
            unstructured_days=body.retention.unstructuredDays,
            audit_days=body.retention.auditDays,
        )
    data_sources = None
    if body.dataSources is not None:
        data_sources = tuple(
            DataSourcePatch(
                name=item.name,
                poll_interval_ms=item.pollIntervalMs,
                timeout_seconds=item.timeoutSeconds,
                quality_fallback=item.qualityFallback,
            )
            for item in body.dataSources
        )
    return SettingsPatch(
        thresholds=thresholds,
        retention=retention,
        data_sources=data_sources,
    )


@dataclass(frozen=True, slots=True)
class _AuditScope:
    """配置变更审计上下文。"""

    actor: str
    role: str


def create_settings_router(
    *,
    settings: Settings,
    service: SettingsService,
    audit: AuditService | None = None,
) -> APIRouter:
    """创建设置读写路由。"""
    router = APIRouter(tags=["设置"])

    def _scope(request: Request) -> _AuditScope:
        actor = str(getattr(request.state, "username", "") or "")
        role = str(getattr(request.state, "role", "") or "")
        if not actor:
            raise AppError(ErrorCode.UNAUTHORIZED, "未认证")
        return _AuditScope(actor=actor, role=role)

    @router.get("/settings", response_model=Envelope, summary="读取平台配置")
    async def read_settings(request: Request) -> Envelope:
        """返回阈值、保留期与数据源（数据源不含令牌）。"""
        _scope(request)
        return Envelope.success(data=_view(service.snapshot()))

    @router.put("/settings", response_model=Envelope, summary="保存平台配置")
    async def update_settings(
        request: Request,
        body: SettingsUpdateRequest,
        csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    ) -> Envelope:
        """校验通过后原子写入；非法配置返回 400 且原值不变。"""
        verify_csrf(request, settings, csrf_cookie)
        scope = _scope(request)
        try:
            service.update(_to_patch(body))
        except SettingsValidationError as exc:
            if audit is not None:
                audit.record(
                    action=AuditAction.CONFIG_CHANGE,
                    actor=scope.actor,
                    role=scope.role,
                    target_type="settings",
                    target_id="local.yaml",
                    result=AuditResult.FAILURE,
                    detail_json=json.dumps(
                        {"reason": "validation_failed", "issues": list(exc.messages)},
                        ensure_ascii=False,
                    ),
                )
            raise AppError(ErrorCode.BAD_REQUEST, str(exc)) from exc

        if audit is not None:
            audit.record(
                action=AuditAction.CONFIG_CHANGE,
                actor=scope.actor,
                role=scope.role,
                target_type="settings",
                target_id="local.yaml",
                detail_json=json.dumps(
                    {
                        "groups": [
                            name
                            for name, value in (
                                ("thresholds", body.thresholds),
                                ("retention", body.retention),
                                ("dataSources", body.dataSources),
                            )
                            if value is not None
                        ]
                    },
                    ensure_ascii=False,
                ),
            )
        return Envelope.success(data=_view(service.snapshot()), message="配置已保存")

    return router
