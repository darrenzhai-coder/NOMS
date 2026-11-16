"""运维数据 SQLite 行转换器（F-DATA-06）。

把数据库行元组转为领域聚合根；与仓储 CRUD 分离以控制单文件行数。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime

from nom.domain.operations import (
    InspectionContent,
    InspectionRecord,
    InspectionType,
    LubricationContent,
    LubricationRecord,
    LubricationType,
    MaintenanceContent,
    MaintenanceRecord,
    MaintenanceType,
    OperationsSource,
    OperationsStatus,
    SparePart,
    SparePartContent,
    SparePartStatus,
)

_LOGGER = logging.getLogger("nom.adapters.operations_sqlite")

# 表名（供主模块引用）
TABLE_MAINTENANCE = "maintenance_records"
TABLE_INSPECTION = "inspection_records"
TABLE_SPARE = "spare_parts"
TABLE_LUBRICATION = "lubrication_records"

# 列顺序（固定，避免凭列序）
COLS = (
    "id, equipment_id, type, recorded_at, operator_id, content, "
    "attachments, status, source, content_sha256, created_at, updated_at"
)


def parse_iso(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def parse_attachments(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        _LOGGER.warning("attachments 解析失败，返回空列表：%r", value)
        return []


def serialize_attachments(attachments: list[str]) -> str:
    return json.dumps(attachments, ensure_ascii=False)


def to_maintenance(row: tuple) -> MaintenanceRecord:
    content_data = json.loads(row[5]) if row[5] else {}
    return MaintenanceRecord(
        id=row[0],
        equipment_id=row[1],
        type=MaintenanceType(row[2]),
        recorded_at=parse_iso(row[3]),
        operator_id=row[4],
        content=MaintenanceContent(
            work_order_id=content_data.get("work_order_id", ""),
            description=content_data.get("description", ""),
            parts_used=content_data.get("parts_used", []),
            duration_minutes=int(content_data.get("duration_minutes", 0)),
        ),
        attachments=parse_attachments(row[6]),
        status=OperationsStatus(row[7]) if row[7] else OperationsStatus.CONFIRMED,
        source=OperationsSource(row[8]) if row[8] else OperationsSource.MANUAL,
        content_sha256=row[9] or "",
    )


def to_inspection(row: tuple) -> InspectionRecord:
    content_data = json.loads(row[5]) if row[5] else {}
    return InspectionRecord(
        id=row[0],
        equipment_id=row[1],
        type=InspectionType(row[2]),
        recorded_at=parse_iso(row[3]),
        operator_id=row[4],
        content=InspectionContent(
            checklist_id=content_data.get("checklist_id", ""),
            findings=content_data.get("findings", ""),
            passed=bool(content_data.get("passed", True)),
            notes=content_data.get("notes", ""),
        ),
        attachments=parse_attachments(row[6]),
        status=OperationsStatus(row[7]) if row[7] else OperationsStatus.CONFIRMED,
        source=OperationsSource(row[8]) if row[8] else OperationsSource.MANUAL,
        content_sha256=row[9] or "",
    )


def to_spare_part(row: tuple) -> SparePart:
    content_data = json.loads(row[5]) if row[5] else {}
    return SparePart(
        id=row[0],
        equipment_id=row[1],
        type=SparePartStatus(row[2]),
        recorded_at=parse_iso(row[3]),
        operator_id=row[4],
        content=SparePartContent(
            part_number=content_data.get("part_number", ""),
            part_name=content_data.get("part_name", ""),
            specification=content_data.get("specification", ""),
            quantity=int(content_data.get("quantity", 0)),
            unit=content_data.get("unit", ""),
            supplier=content_data.get("supplier", ""),
        ),
        attachments=parse_attachments(row[6]),
        status=OperationsStatus(row[7]) if row[7] else OperationsStatus.CONFIRMED,
        source=OperationsSource(row[8]) if row[8] else OperationsSource.MANUAL,
        content_sha256=row[9] or "",
    )


def to_lubrication(row: tuple) -> LubricationRecord:
    content_data = json.loads(row[5]) if row[5] else {}
    return LubricationRecord(
        id=row[0],
        equipment_id=row[1],
        type=LubricationType(row[2]),
        recorded_at=parse_iso(row[3]),
        operator_id=row[4],
        content=LubricationContent(
            lubricant_type=content_data.get("lubricant_type", ""),
            amount_liters=float(content_data.get("amount_liters", 0.0)),
            method=content_data.get("method", ""),
            point=content_data.get("point", ""),
        ),
        attachments=parse_attachments(row[6]),
        status=OperationsStatus(row[7]) if row[7] else OperationsStatus.CONFIRMED,
        source=OperationsSource(row[8]) if row[8] else OperationsSource.MANUAL,
        content_sha256=row[9] or "",
    )
