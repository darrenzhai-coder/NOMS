"""诊断任务内存演示记录（主文档 §6.3 契约接口）。

- ``run_diagnosis`` 由 API 层在权限校验通过后调用，记录仅存内存；
- 并发写入用模块级锁保护，单一进程内可见；
- 重启即清空，属演示行为，不写数据库、不产生审计以外的持久副作用。

声明：诊断结论为演示口径，不构成故障判定；不得用于生产控制。
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import UTC, datetime

from nom.application.demo_data import demo_equipment_detail

__all__ = [
    "DiagnosisRecord",
    "Contribution",
    "contributions_for",
    "find_record",
    "list_records",
    "record_detail_extra",
    "reset_runtime_records",
    "run_diagnosis",
    "similar_cases_for",
]

_LOCK = threading.Lock()
_RUNTIME: list[DiagnosisRecord] = []

_STATIC_AT = datetime(2026, 11, 6, 14, 30, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class DiagnosisRecord:
    """诊断任务记录。"""

    id: str
    equipment_id: str
    equipment_name: str
    verdict: str
    status: str
    created_at: datetime
    rule_version: str


@dataclass(frozen=True, slots=True)
class Contribution:
    """诊断贡献度（weight 为 0–100 百分比）。"""

    metric: str
    weight: int
    value: float


_STATIC_RECORDS: tuple[DiagnosisRecord, ...] = (
    DiagnosisRecord(
        id="DG-2026-001",
        equipment_id="SG-001",
        equipment_name="蒸汽发生器 A",
        verdict="degraded",
        status="completed",
        created_at=_STATIC_AT,
        rule_version="rules/v1.2",
    ),
    DiagnosisRecord(
        id="DG-2026-002",
        equipment_id="RCP-001",
        equipment_name="反应堆冷却剂泵 A",
        verdict="degraded",
        status="completed",
        created_at=_STATIC_AT,
        rule_version="rules/v1.2",
    ),
)

#: 演示用相似案例（来源标注为仿真，不代表真实历史工单）。
_SIMILAR_CASES: dict[str, tuple[str, ...]] = {
    "SG-001": (
        "DG-2025-118 蒸汽发生器管束压差上升（相似度 0.87，仿真案例）",
        "DG-2024-066 传热管结垢导致传热效率下降（相似度 0.72，仿真案例）",
    ),
    "RCP-001": ("DG-2025-044 冷却剂泵驱动轴振动上升（相似度 0.81，仿真案例）",),
}


def reset_runtime_records() -> None:
    """清空内存记录（测试隔离用）。"""
    with _LOCK:
        _RUNTIME.clear()


def run_diagnosis(
    *,
    task_id: str,
    equipment_id: str,
    equipment_name: str,
    verdict: str,
    now: datetime,
) -> DiagnosisRecord:
    """把一次新的诊断任务追加到内存演示列表。"""
    record = DiagnosisRecord(
        id=task_id,
        equipment_id=equipment_id,
        equipment_name=equipment_name,
        verdict=verdict,
        status="queued",
        created_at=now,
        rule_version="rules/v1.2",
    )
    with _LOCK:
        _RUNTIME.append(record)
    return record


def _all_records() -> list[DiagnosisRecord]:
    """返回静态 + 运行时记录（运行时在前）。"""
    with _LOCK:
        runtime = list(_RUNTIME)
    return runtime + list(_STATIC_RECORDS)


def list_records(page: int, page_size: int) -> tuple[list[DiagnosisRecord], int]:
    """分页返回诊断记录（按创建时间倒序）。"""
    records = sorted(_all_records(), key=lambda item: (item.created_at, item.id), reverse=True)
    total = len(records)
    start = (page - 1) * page_size
    return records[start : start + page_size], total


def find_record(diagnosis_id: str) -> DiagnosisRecord | None:
    """按 ID 查询记录；未命中返回 ``None``（不伪造记录）。"""
    for record in _all_records():
        if record.id == diagnosis_id:
            return record
    return None


def contributions_for(equipment_id: str) -> tuple[Contribution, ...]:
    """由演示测点生成诊断贡献度（前三项，权重合计 100）。"""
    detail = demo_equipment_detail(equipment_id)
    if detail is None:
        return ()
    sensors = list(detail.get("sensors") or [])[:3]
    weights = (40, 35, 25)
    return tuple(
        Contribution(
            metric=str(sensor.get("name", "")),
            weight=weights[index],
            value=float(sensor.get("value", 0.0) or 0.0),
        )
        for index, sensor in enumerate(sensors)
    )


def similar_cases_for(equipment_id: str) -> tuple[str, ...]:
    """返回演示相似案例（无匹配时为空元组，不编造）。"""
    return _SIMILAR_CASES.get(equipment_id, ())


def record_detail_extra(diagnosis_id: str) -> dict[str, object]:
    """补充 ``GET /api/diagnosis/{id}`` 的贡献度与相似案例字段。"""
    record = find_record(diagnosis_id)
    equipment_id = record.equipment_id if record is not None else "SG-001"
    return {
        "contributions": [
            {"metric": item.metric, "weight": item.weight, "value": item.value}
            for item in contributions_for(equipment_id)
        ],
        "similarCases": list(similar_cases_for(equipment_id)),
    }
