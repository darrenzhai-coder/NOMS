"""``GET /api/data-catalog``：数据分类与存储规则目录（F-DATA-04）。

只读接口，返回三类数据的存储规则声明与运行侧核验结果，用于证明
GB/T 46129—2025 6.1.4.2 的分类与存储规则可被机器读取与审计。
鉴权由 F-SYS-07 统一接入；当前与既有 ``/api`` 只读路由保持一致。
"""

from __future__ import annotations

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from nom.api.schemas.data_catalog import to_catalog_model
from nom.api.schemas.envelope import Envelope
from nom.application.data_catalog import build_catalog_report
from nom.domain.data_classification import DataClassificationCatalog
from nom.ports.data_catalog import DataCatalogProbe

__all__ = ["create_data_catalog_router"]


def create_data_catalog_router(
    *,
    catalog: DataClassificationCatalog,
    probe: DataCatalogProbe,
) -> APIRouter:
    """创建数据分类目录路由。"""
    router = APIRouter(tags=["数据治理"], prefix="/api")

    @router.get("/data-catalog", response_model=Envelope, summary="数据分类与存储规则目录")
    async def data_catalog() -> Envelope:
        report = await run_in_threadpool(build_catalog_report, catalog, probe)
        return Envelope.success(data=to_catalog_model(report), message="成功")

    return router
