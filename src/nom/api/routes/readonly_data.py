"""只读实时/准实时数据查询路由（F-DATA-02、ADR-0016）。

只注册 GET/HEAD；未注册的写方法由框架返回 405。
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Query

from nom.api.schemas.envelope import VersionedEnvelope
from nom.application.errors import ErrorCode
from nom.application.readonly_data_service import (
    ReadonlyDataService,
    ValidationError,
)
from nom.ports.readonly_data import EquipmentRecord, QualityRecord, TimeSeriesPoint

__all__ = ["create_readonly_data_router"]


def create_readonly_data_router(service: ReadonlyDataService) -> APIRouter:
    """创建只读数据路由。"""
    router = APIRouter(prefix="/api/v1/data", tags=["只读数据"])

    @router.get("/equipment", response_model=VersionedEnvelope, summary="设备列表（只读）")
    def list_equipment(
        system_id: str | None = Query(default=None, description="系统过滤"),
        code: str | None = Query(default=None, description="设备编码过滤"),
        name: str | None = Query(default=None, description="设备名称过滤"),
        page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
        page_size: int = Query(default=20, ge=1, le=200, description="每页条数，上限 200"),
    ) -> VersionedEnvelope:
        return _guard(
            lambda: _page_payload(
                service.list_equipment(
                    system_id=system_id,
                    code=code,
                    name=name,
                    page=page,
                    page_size=page_size,
                ),
                _equipment_dict,
            )
        )

    @router.get(
        "/equipment/{equipment_id}",
        response_model=VersionedEnvelope,
        summary="设备详情（只读）",
    )
    def get_equipment(equipment_id: str) -> VersionedEnvelope:
        def _load() -> dict[str, object]:
            record = service.get_equipment(equipment_id)
            if record is None:
                return {}
            return asdict(record)

        try:
            payload = _load()
        except ValidationError as exc:
            return VersionedEnvelope.failure(ErrorCode.BAD_REQUEST, str(exc))
        if not payload:
            return VersionedEnvelope.failure(ErrorCode.NOT_FOUND, "设备不存在")
        return VersionedEnvelope.success(data=payload)

    @router.get("/timeseries", response_model=VersionedEnvelope, summary="时序查询（只读）")
    def query_time_series(
        equipment_id: str = Query(..., description="设备标识"),
        sensor_id: list[str] = Query(default=[], description="测点过滤，可重复"),
        start: datetime = Query(..., description="起始时间（含，UTC ISO 8601）"),
        end: datetime = Query(..., description="结束时间（不含，UTC ISO 8601）"),
        page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
        page_size: int = Query(default=100, ge=1, le=200, description="每页条数，上限 200"),
    ) -> VersionedEnvelope:
        return _guard(
            lambda: _page_payload(
                service.query_time_series(
                    equipment_id=equipment_id,
                    sensor_ids=tuple(sensor_id),
                    start=start,
                    end=end,
                    page=page,
                    page_size=page_size,
                ),
                _time_series_dict,
            )
        )

    @router.get("/quality", response_model=VersionedEnvelope, summary="质量位查询（只读）")
    def query_quality(
        equipment_id: str = Query(..., description="设备标识"),
        sensor_id: str | None = Query(default=None, description="测点过滤"),
        start: datetime = Query(..., description="起始时间（含，UTC ISO 8601）"),
        end: datetime = Query(..., description="结束时间（不含，UTC ISO 8601）"),
        page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
        page_size: int = Query(default=100, ge=1, le=200, description="每页条数，上限 200"),
    ) -> VersionedEnvelope:
        return _guard(
            lambda: _page_payload(
                service.query_quality(
                    equipment_id=equipment_id,
                    sensor_id=sensor_id,
                    start=start,
                    end=end,
                    page=page,
                    page_size=page_size,
                ),
                _quality_dict,
            )
        )

    return router


def _guard(loader) -> VersionedEnvelope:
    """把服务层异常转为统一信封。"""
    try:
        payload = loader()
    except ValidationError as exc:
        return VersionedEnvelope.failure(ErrorCode.BAD_REQUEST, str(exc))
    except RuntimeError as exc:
        return VersionedEnvelope.failure(ErrorCode.UNAVAILABLE, str(exc))
    return VersionedEnvelope.success(data=payload)


def _page_payload(result, serializer) -> dict[str, object]:
    payload = result.meta()
    payload["items"] = [serializer(item) for item in result.items]
    return payload


def _equipment_dict(item: EquipmentRecord) -> dict[str, object]:
    return asdict(item)


def _time_series_dict(item: TimeSeriesPoint) -> dict[str, object]:
    return asdict(item)


def _quality_dict(item: QualityRecord) -> dict[str, object]:
    return asdict(item)
