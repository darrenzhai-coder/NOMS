"""运维数据仓储端口（F-DATA-06，GB/T 46129 6.2.3）。

本模块只暴露 Protocol，实现在 adapters 层。
业务代码禁止直接 import 任何适配器。
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

from nom.domain.operations import (
    InspectionRecord,
    Lifecycle,
    LubricationRecord,
    MaintenanceRecord,
    SparePart,
)

__all__ = ["OperationsRepository"]


@runtime_checkable
class OperationsRepository(Protocol):
    """运维数据仓储端口。

    所有写操作由 application 层服务协调，遵守单写者原则。
    时间窗口查询：from_time / to_time 为 None 表示不设限。
    """

    # ---- 维修工单 ----
    def save_maintenance(self, record: MaintenanceRecord) -> None: ...
    def get_maintenance(self, record_id: str) -> MaintenanceRecord | None: ...
    def list_maintenance(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[MaintenanceRecord]: ...

    # ---- 巡检记录 ----
    def save_inspection(self, record: InspectionRecord) -> None: ...
    def get_inspection(self, record_id: str) -> InspectionRecord | None: ...
    def list_inspection(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[InspectionRecord]: ...

    # ---- 备件台账 ----
    def save_spare_part(self, record: SparePart) -> None: ...
    def get_spare_part(self, record_id: str) -> SparePart | None: ...
    def list_spare_part(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[SparePart]: ...

    # ---- 润滑记录 ----
    def save_lubrication(self, record: LubricationRecord) -> None: ...
    def get_lubrication(self, record_id: str) -> LubricationRecord | None: ...
    def list_lubrication(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[LubricationRecord]: ...

    # ---- 生命周期 ----
    def get_lifecycle(self, equipment_id: str) -> Lifecycle | None: ...
    def save_lifecycle(self, equipment_id: str, lifecycle: Lifecycle) -> None: ...
