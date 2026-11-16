"""运维数据应用服务（F-DATA-06）。

协调仓储与设备生命周期：写入运维记录时自动更新 equipment.lifecycle.operating_hours。
所有写操作遵守单写者原则（由调用方保证）。
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime

from nom.domain.operations import (
    InspectionRecord,
    Lifecycle,
    LubricationRecord,
    MaintenanceRecord,
    OperationsStatus,
    SparePart,
)
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen
from nom.ports.operations_repository import OperationsRepository

__all__ = ["OperationsService", "RecordQuery"]

_LOGGER = logging.getLogger("nom.application.operations_service")


@dataclass(frozen=True, slots=True)
class RecordQuery:
    """运维记录查询参数。"""

    equipment_id: str
    from_time: datetime | None = None
    to_time: datetime | None = None


class OperationsService:
    """运维数据应用服务。"""

    __slots__ = ("_repo", "_idgen", "_clock")

    def __init__(
        self,
        repo: OperationsRepository,
        *,
        idgen: IdGen,
        clock: Clock,
    ) -> None:
        self._repo = repo
        self._idgen = idgen
        self._clock = clock

    # -----------------------------------------------------------------
    # 维修工单
    # -----------------------------------------------------------------
    def create_maintenance(
        self,
        *,
        equipment_id: str,
        type: str,
        recorded_at: datetime,
        operator_id: str,
        content: dict,
        attachments: list[str] | None = None,
        source: str = "manual",
    ) -> MaintenanceRecord:
        """创建并保存维修工单，同时更新设备运行小时数。"""
        from nom.domain.operations import (
            MaintenanceContent,
            MaintenanceRecord,
            MaintenanceType,
            OperationsSource,
        )

        content_obj = MaintenanceContent(
            work_order_id=content.get("work_order_id", ""),
            description=content.get("description", ""),
            parts_used=content.get("parts_used", []),
            duration_minutes=int(content.get("duration_minutes", 0)),
        )
        content_sha256 = hashlib.sha256(
            json.dumps(content, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        record = MaintenanceRecord(
            id=self._idgen.new_id(),
            equipment_id=equipment_id,
            type=MaintenanceType(type),
            recorded_at=recorded_at,
            operator_id=operator_id,
            content=content_obj,
            attachments=attachments or [],
            status=OperationsStatus.CONFIRMED,
            source=OperationsSource(source),
            content_sha256=content_sha256,
        )
        self._repo.save_maintenance(record)
        self._update_operating_hours(equipment_id, recorded_at, record.content.duration_minutes)
        _LOGGER.info("维修工单已创建：equipment=%s record=%s", equipment_id, record.id)
        return record

    def get_maintenance(self, record_id: str) -> MaintenanceRecord | None:
        return self._repo.get_maintenance(record_id)

    def list_maintenance(self, query: RecordQuery) -> list[MaintenanceRecord]:
        return self._repo.list_maintenance(
            query.equipment_id,
            from_time=query.from_time,
            to_time=query.to_time,
        )

    # -----------------------------------------------------------------
    # 巡检记录
    # -----------------------------------------------------------------
    def create_inspection(
        self,
        *,
        equipment_id: str,
        type: str,
        recorded_at: datetime,
        operator_id: str,
        content: dict,
        attachments: list[str] | None = None,
        source: str = "manual",
    ) -> InspectionRecord:
        from nom.domain.operations import (
            InspectionContent,
            InspectionRecord,
            InspectionType,
            OperationsSource,
        )

        content_obj = InspectionContent(
            checklist_id=content.get("checklist_id", ""),
            findings=content.get("findings", ""),
            passed=bool(content.get("passed", True)),
            notes=content.get("notes", ""),
        )
        content_sha256 = hashlib.sha256(
            json.dumps(content, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        record = InspectionRecord(
            id=self._idgen.new_id(),
            equipment_id=equipment_id,
            type=InspectionType(type),
            recorded_at=recorded_at,
            operator_id=operator_id,
            content=content_obj,
            attachments=attachments or [],
            status=OperationsStatus.CONFIRMED,
            source=OperationsSource(source),
            content_sha256=content_sha256,
        )
        self._repo.save_inspection(record)
        _LOGGER.info("巡检记录已创建：equipment=%s record=%s", equipment_id, record.id)
        return record

    def get_inspection(self, record_id: str) -> InspectionRecord | None:
        return self._repo.get_inspection(record_id)

    def list_inspection(self, query: RecordQuery) -> list[InspectionRecord]:
        return self._repo.list_inspection(
            query.equipment_id,
            from_time=query.from_time,
            to_time=query.to_time,
        )

    # -----------------------------------------------------------------
    # 备件台账
    # -----------------------------------------------------------------
    def create_spare_part(
        self,
        *,
        equipment_id: str,
        type: str,
        recorded_at: datetime,
        operator_id: str,
        content: dict,
        attachments: list[str] | None = None,
        source: str = "manual",
    ) -> SparePart:
        from nom.domain.operations import (
            OperationsSource,
            SparePart,
            SparePartContent,
            SparePartStatus,
        )

        content_obj = SparePartContent(
            part_number=content.get("part_number", ""),
            part_name=content.get("part_name", ""),
            specification=content.get("specification", ""),
            quantity=int(content.get("quantity", 0)),
            unit=content.get("unit", ""),
            supplier=content.get("supplier", ""),
        )
        content_sha256 = hashlib.sha256(
            json.dumps(content, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        record = SparePart(
            id=self._idgen.new_id(),
            equipment_id=equipment_id,
            type=SparePartStatus(type),
            recorded_at=recorded_at,
            operator_id=operator_id,
            content=content_obj,
            attachments=attachments or [],
            status=OperationsStatus.CONFIRMED,
            source=OperationsSource(source),
            content_sha256=content_sha256,
        )
        self._repo.save_spare_part(record)
        _LOGGER.info("备件记录已创建：equipment=%s record=%s", equipment_id, record.id)
        return record

    def get_spare_part(self, record_id: str) -> SparePart | None:
        return self._repo.get_spare_part(record_id)

    def list_spare_part(self, query: RecordQuery) -> list[SparePart]:
        return self._repo.list_spare_part(
            query.equipment_id,
            from_time=query.from_time,
            to_time=query.to_time,
        )

    # -----------------------------------------------------------------
    # 润滑记录
    # -----------------------------------------------------------------
    def create_lubrication(
        self,
        *,
        equipment_id: str,
        type: str,
        recorded_at: datetime,
        operator_id: str,
        content: dict,
        attachments: list[str] | None = None,
        source: str = "manual",
    ) -> LubricationRecord:
        from nom.domain.operations import (
            LubricationContent,
            LubricationRecord,
            LubricationType,
            OperationsSource,
        )

        content_obj = LubricationContent(
            lubricant_type=content.get("lubricant_type", ""),
            amount_liters=float(content.get("amount_liters", 0.0)),
            method=content.get("method", ""),
            point=content.get("point", ""),
        )
        content_sha256 = hashlib.sha256(
            json.dumps(content, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        record = LubricationRecord(
            id=self._idgen.new_id(),
            equipment_id=equipment_id,
            type=LubricationType(type),
            recorded_at=recorded_at,
            operator_id=operator_id,
            content=content_obj,
            attachments=attachments or [],
            status=OperationsStatus.CONFIRMED,
            source=OperationsSource(source),
            content_sha256=content_sha256,
        )
        self._repo.save_lubrication(record)
        _LOGGER.info("润滑记录已创建：equipment=%s record=%s", equipment_id, record.id)
        return record

    def get_lubrication(self, record_id: str) -> LubricationRecord | None:
        return self._repo.get_lubrication(record_id)

    def list_lubrication(self, query: RecordQuery) -> list[LubricationRecord]:
        return self._repo.list_lubrication(
            query.equipment_id,
            from_time=query.from_time,
            to_time=query.to_time,
        )

    # -----------------------------------------------------------------
    # 生命周期
    # -----------------------------------------------------------------
    def get_lifecycle(self, equipment_id: str) -> Lifecycle | None:
        return self._repo.get_lifecycle(equipment_id)

    def _update_operating_hours(
        self, equipment_id: str, recorded_at: datetime, duration_minutes: int
    ) -> None:
        """累加设备运行小时数。"""
        lifecycle = self._repo.get_lifecycle(equipment_id)
        if lifecycle is None:
            lifecycle = Lifecycle()
        additional_hours = max(0, duration_minutes // 60)
        new_hours = lifecycle.operating_hours + additional_hours
        new_lifecycle = lifecycle.with_hours(new_hours)
        self._repo.save_lifecycle(equipment_id, new_lifecycle)
        _LOGGER.info(
            "设备运行小时数更新：equipment=%s hours=%s (+%s)",
            equipment_id,
            new_hours,
            additional_hours,
        )
