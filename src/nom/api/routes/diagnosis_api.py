"""诊断任务契约端点（主文档 §6.3）。

``POST /api/diagnosis/run`` 属写操作，权限由 ``domain.authz`` 映射为
``WARNING_WRITE``（operator/admin）；结论为演示口径，不构成故障判定。
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from nom.api.schemas.envelope import Envelope
from nom.api.schemas.harmony import DiagnosisRunRequest
from nom.application.demo_data import demo_equipment_detail
from nom.application.diagnosis_demo import list_records, run_diagnosis
from nom.application.errors import AppError, ErrorCode
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen

__all__ = ["create_diagnosis_router"]


def create_diagnosis_router(*, clock: Clock, idgen: IdGen) -> APIRouter:
    """创建诊断路由（路径不带 ``/api`` 前缀）。"""
    router = APIRouter(tags=["诊断"])

    @router.post(
        "/diagnosis/run",
        response_model=Envelope,
        summary="发起诊断任务",
        description="设备不存在返回 404；任务 ID 由 ``IdGen`` 端口生成。",
    )
    async def diagnosis_run(body: DiagnosisRunRequest) -> Envelope:
        """创建一条内存演示诊断记录并返回任务标识。"""
        detail = demo_equipment_detail(body.equipment_id)
        if detail is None:
            raise AppError(ErrorCode.NOT_FOUND, f"设备不存在：{body.equipment_id}")
        score = int(detail.get("healthScore", 0))
        verdict = "degraded" if score < 80 else "normal"
        record = run_diagnosis(
            task_id=idgen.new_id(),
            equipment_id=str(detail["id"]),
            equipment_name=str(detail["name"]),
            verdict=verdict,
            now=clock.now_utc(),
        )
        return Envelope.success(
            data={"task_id": record.id, "status": record.status},
            message="诊断任务已创建",
        )

    @router.get("/diagnosis", response_model=Envelope, summary="诊断记录列表")
    async def diagnosis_list(
        page: int = Query(1, ge=1, description="页码，从 1 开始"),
        page_size: int = Query(20, ge=1, le=200, description="每页条数，上限 200"),
    ) -> Envelope:
        """分页返回静态演示记录与本次进程内新增记录。"""
        records, total = list_records(page, page_size)
        return Envelope.success(
            data={
                "items": [
                    {
                        "id": record.id,
                        "equipmentId": record.equipment_id,
                        "equipmentName": record.equipment_name,
                        "verdict": record.verdict,
                        "status": record.status,
                        "createdAt": record.created_at.isoformat(),
                        "ruleVersion": record.rule_version,
                    }
                    for record in records
                ],
                "total": total,
                "page": page,
                "page_size": page_size,
            },
            message="成功",
        )

    return router
