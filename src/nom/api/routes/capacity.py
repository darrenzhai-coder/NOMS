"""容量规格 API 路由（F-SYS-11、GB/T 46129 7.4.1.1）。

提供容量规格查询、校验与 OSA-CBM 映射文档的 RESTful 接口。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query

from nom.api.schemas.envelope import Envelope
from nom.application.capacity_service import CapacityService
from nom.domain.capacity import CapacityUsage, OsaCbmLayer

__all__ = [
    "create_capacity_router",
    "inject_capacity_service",
]

_LOGGER = logging.getLogger("nom.api.capacity")

# 运行时注入的容量服务实例
_capacity_service: CapacityService | None = None


def create_capacity_router(capacity_service: CapacityService | None = None) -> APIRouter:
    """创建容量规格路由。

    Args:
        capacity_service: 容量服务实例（由 bootstrap 注入）
    """
    router = APIRouter(tags=["容量规格"])

    # 注入服务（如果提供）
    if capacity_service is not None:
        inject_capacity_service(capacity_service)

    @router.get(
        "/api/capacity/spec",
        response_model=Envelope,
        summary="获取容量规格",
        description="获取指定 OSA-CBM 层级的容量规格。",
    )
    async def get_capacity_spec(
        layer: str = Query(..., description="OSA-CBM 层级: asset/component/subsystem/system"),
    ) -> Envelope:
        """获取指定层级的容量规格。"""
        cs = _get_capacity_service()
        try:
            osa_layer = OsaCbmLayer(layer)
        except ValueError:
            return Envelope.failure(
                400,
                message=f"无效层级: {layer}，可选值: {[item.value for item in OsaCbmLayer]}",
            )
        spec = cs.get_spec(osa_layer)
        return Envelope.success(spec.to_dict())

    @router.get(
        "/api/capacity/specs",
        response_model=Envelope,
        summary="获取所有容量规格",
        description="获取所有 OSA-CBM 层级的容量规格。",
    )
    async def get_all_capacity_specs() -> Envelope:
        """获取所有层级的容量规格。"""
        cs = _get_capacity_service()
        specs = cs.get_all_specs()
        return Envelope.success([s.to_dict() for s in specs])

    @router.get(
        "/api/capacity/mapping",
        response_model=Envelope,
        summary="获取 OSA-CBM 映射文档",
        description="生成 OSA-CBM 四层映射文档（GB/T 46129 7.4.1.1）。",
    )
    async def get_capacity_mapping() -> Envelope:
        """生成 OSA-CBM 四层映射文档。"""
        cs = _get_capacity_service()
        doc = cs.generate_mapping_doc()
        return Envelope.success(doc)

    @router.post(
        "/api/capacity/validate",
        response_model=Envelope,
        summary="校验容量使用",
        description="校验当前使用是否超出容量规格。",
    )
    async def validate_capacity(
        layer: str = Query(..., description="OSA-CBM 层级"),
        current_equipment: int = Query(0, ge=0, description="当前设备数"),
        current_sensors: int = Query(0, ge=0, description="当前测点数"),
        current_data_points_per_sec: int = Query(0, ge=0, description="当前数据速率 (点/秒)"),
        storage_used_gb: float = Query(0.0, ge=0, description="已用存储 (GB)"),
    ) -> Envelope:
        """校验当前使用是否超出容量规格。"""
        cs = _get_capacity_service()
        try:
            osa_layer = OsaCbmLayer(layer)
        except ValueError:
            return Envelope.failure(
                400,
                message=f"无效层级: {layer}，可选值: {[item.value for item in OsaCbmLayer]}",
            )
        spec = cs.get_spec(osa_layer)
        usage = CapacityUsage(
            current_equipment=current_equipment,
            current_sensors=current_sensors,
            current_data_points_per_sec=current_data_points_per_sec,
            storage_used_gb=storage_used_gb,
        )
        result = cs.validate_usage(spec, usage)
        return Envelope.success(result.to_dict())

    return router


def inject_capacity_service(service: CapacityService) -> None:
    """注入容量服务实例（由 bootstrap 调用）。"""
    global _capacity_service
    _capacity_service = service
    _LOGGER.info("容量服务已装配：%s", type(service).__name__)


def _get_capacity_service() -> CapacityService:  # pragma: no cover - injected by bootstrap
    if _capacity_service is None:
        raise HTTPException(status_code=503, detail="容量服务未装配")
    return _capacity_service
