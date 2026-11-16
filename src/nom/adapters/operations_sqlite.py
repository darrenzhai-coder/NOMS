"""运维数据 SQLite 仓储实现（F-DATA-06）。

CRUD + 时间窗口查询；生命周期元数据单独存储在 equipment 表的 lifecycle 列。
所有时间以 ISO8601 文本存储，由 Clock 注入，禁止 datetime.now()。
行转换器拆入 operations_sqlite_row.py 以控制单文件行数。
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from nom.adapters.operations_sqlite_row import (
    COLS,
    TABLE_INSPECTION,
    TABLE_LUBRICATION,
    TABLE_MAINTENANCE,
    TABLE_SPARE,
    parse_iso,
    serialize_attachments,
    to_inspection,
    to_lubrication,
    to_maintenance,
    to_spare_part,
)
from nom.db.engine import connect, connect_readonly
from nom.domain.operations import (
    InspectionRecord,
    Lifecycle,
    LubricationRecord,
    MaintenanceRecord,
    SparePart,
)

_LOGGER = logging.getLogger("nom.adapters.operations_sqlite")


def _iso(dt: datetime) -> str:
    return dt.isoformat()


class SqliteOperationsRepository:
    """运维数据仓储（SQLite 实现）。"""

    __slots__ = ("_db_path", "_readonly")

    def __init__(self, db_path: Path, *, readonly: bool = False) -> None:
        self._db_path = db_path
        # 只读服务（D-03）以 mode=ro 打开；写方法仅由 nom-writer 调用。
        self._readonly = readonly

    def _connect(self) -> sqlite3.Connection:
        if self._readonly:
            return connect_readonly(self._db_path)
        return connect(self._db_path)

    # -----------------------------------------------------------------
    # 维修工单
    # -----------------------------------------------------------------
    def save_maintenance(self, record: MaintenanceRecord) -> None:
        content_json = json.dumps(
            {
                "work_order_id": record.content.work_order_id,
                "description": record.content.description,
                "parts_used": record.content.parts_used,
                "duration_minutes": record.content.duration_minutes,
            },
            ensure_ascii=False,
        )
        conn = self._connect()
        try:
            conn.execute(
                f"INSERT OR REPLACE INTO {TABLE_MAINTENANCE} "
                f"(id, equipment_id, type, recorded_at, operator_id, content, "
                f"attachments, status, source, content_sha256, created_at, updated_at) "
                f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.equipment_id,
                    record.type.value,
                    _iso(record.recorded_at),
                    record.operator_id,
                    content_json,
                    serialize_attachments(record.attachments),
                    record.status.value,
                    record.source.value,
                    record.content_sha256,
                    _iso(record.recorded_at),
                    _iso(record.recorded_at),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_maintenance(self, record_id: str) -> MaintenanceRecord | None:
        conn = self._connect()
        try:
            row = conn.execute(
                f"SELECT {COLS} FROM {TABLE_MAINTENANCE} WHERE id = ?", (record_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return to_maintenance(row)

    def list_maintenance(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[MaintenanceRecord]:
        return self._list_records(
            TABLE_MAINTENANCE, equipment_id, from_time, to_time, to_maintenance
        )

    # -----------------------------------------------------------------
    # 巡检记录
    # -----------------------------------------------------------------
    def save_inspection(self, record: InspectionRecord) -> None:
        content_json = json.dumps(
            {
                "checklist_id": record.content.checklist_id,
                "findings": record.content.findings,
                "passed": record.content.passed,
                "notes": record.content.notes,
            },
            ensure_ascii=False,
        )
        conn = self._connect()
        try:
            conn.execute(
                f"INSERT OR REPLACE INTO {TABLE_INSPECTION} "
                f"(id, equipment_id, type, recorded_at, operator_id, content, "
                f"attachments, status, source, content_sha256, created_at, updated_at) "
                f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.equipment_id,
                    record.type.value,
                    _iso(record.recorded_at),
                    record.operator_id,
                    content_json,
                    serialize_attachments(record.attachments),
                    record.status.value,
                    record.source.value,
                    record.content_sha256,
                    _iso(record.recorded_at),
                    _iso(record.recorded_at),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_inspection(self, record_id: str) -> InspectionRecord | None:
        conn = self._connect()
        try:
            row = conn.execute(
                f"SELECT {COLS} FROM {TABLE_INSPECTION} WHERE id = ?", (record_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return to_inspection(row)

    def list_inspection(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[InspectionRecord]:
        return self._list_records(TABLE_INSPECTION, equipment_id, from_time, to_time, to_inspection)

    # -----------------------------------------------------------------
    # 备件台账
    # -----------------------------------------------------------------
    def save_spare_part(self, record: SparePart) -> None:
        content_json = json.dumps(
            {
                "part_number": record.content.part_number,
                "part_name": record.content.part_name,
                "specification": record.content.specification,
                "quantity": record.content.quantity,
                "unit": record.content.unit,
                "supplier": record.content.supplier,
            },
            ensure_ascii=False,
        )
        conn = self._connect()
        try:
            conn.execute(
                f"INSERT OR REPLACE INTO {TABLE_SPARE} "
                f"(id, equipment_id, type, recorded_at, operator_id, content, "
                f"attachments, status, source, content_sha256, created_at, updated_at) "
                f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.equipment_id,
                    record.type.value,
                    _iso(record.recorded_at),
                    record.operator_id,
                    content_json,
                    serialize_attachments(record.attachments),
                    record.status.value,
                    record.source.value,
                    record.content_sha256,
                    _iso(record.recorded_at),
                    _iso(record.recorded_at),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_spare_part(self, record_id: str) -> SparePart | None:
        conn = self._connect()
        try:
            row = conn.execute(
                f"SELECT {COLS} FROM {TABLE_SPARE} WHERE id = ?", (record_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return to_spare_part(row)

    def list_spare_part(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[SparePart]:
        return self._list_records(TABLE_SPARE, equipment_id, from_time, to_time, to_spare_part)

    # -----------------------------------------------------------------
    # 润滑记录
    # -----------------------------------------------------------------
    def save_lubrication(self, record: LubricationRecord) -> None:
        content_json = json.dumps(
            {
                "lubricant_type": record.content.lubricant_type,
                "amount_liters": record.content.amount_liters,
                "method": record.content.method,
                "point": record.content.point,
            },
            ensure_ascii=False,
        )
        conn = self._connect()
        try:
            conn.execute(
                f"INSERT OR REPLACE INTO {TABLE_LUBRICATION} "
                f"(id, equipment_id, type, recorded_at, operator_id, content, "
                f"attachments, status, source, content_sha256, created_at, updated_at) "
                f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.equipment_id,
                    record.type.value,
                    _iso(record.recorded_at),
                    record.operator_id,
                    content_json,
                    serialize_attachments(record.attachments),
                    record.status.value,
                    record.source.value,
                    record.content_sha256,
                    _iso(record.recorded_at),
                    _iso(record.recorded_at),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_lubrication(self, record_id: str) -> LubricationRecord | None:
        conn = self._connect()
        try:
            row = conn.execute(
                f"SELECT {COLS} FROM {TABLE_LUBRICATION} WHERE id = ?", (record_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return to_lubrication(row)

    def list_lubrication(
        self,
        equipment_id: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[LubricationRecord]:
        return self._list_records(
            TABLE_LUBRICATION, equipment_id, from_time, to_time, to_lubrication
        )

    # -----------------------------------------------------------------
    # 生命周期
    # -----------------------------------------------------------------
    def get_lifecycle(self, equipment_id: str) -> Lifecycle | None:
        """从 equipment 表读取 lifecycle JSON。"""
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT lifecycle_json FROM equipment WHERE id = ?", (equipment_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None or row[0] is None:
            return None
        try:
            data = json.loads(row[0])
        except json.JSONDecodeError:
            _LOGGER.warning("equipment.lifecycle_json 解析失败：%s", equipment_id)
            return None
        return Lifecycle(
            installed_at=parse_iso(data.get("installed_at")),
            commissioned_at=parse_iso(data.get("commissioned_at")),
            decommissioned_at=parse_iso(data.get("decommissioned_at")),
            operating_hours=int(data.get("operating_hours", 0)),
            last_overhaul_at=parse_iso(data.get("last_overhaul_at")),
        )

    def save_lifecycle(self, equipment_id: str, lifecycle: Lifecycle) -> None:
        """把 lifecycle 序列化为 JSON 写入 equipment.lifecycle_json。"""
        data: dict[str, object] = {
            "installed_at": _iso(lifecycle.installed_at) if lifecycle.installed_at else None,
            "commissioned_at": _iso(lifecycle.commissioned_at)
            if lifecycle.commissioned_at
            else None,
            "decommissioned_at": _iso(lifecycle.decommissioned_at)
            if lifecycle.decommissioned_at
            else None,
            "operating_hours": lifecycle.operating_hours,
            "last_overhaul_at": _iso(lifecycle.last_overhaul_at)
            if lifecycle.last_overhaul_at
            else None,
        }
        conn = self._connect()
        try:
            conn.execute(
                "UPDATE equipment SET lifecycle_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(data, ensure_ascii=False), _iso(datetime.utcnow()), equipment_id),
            )
            conn.commit()
        finally:
            conn.close()

    # -----------------------------------------------------------------
    # 内部：时间窗口查询
    # -----------------------------------------------------------------
    def _list_records(
        self,
        table: str,
        equipment_id: str,
        from_time: datetime | None,
        to_time: datetime | None,
        converter: Callable,
    ) -> list[object]:
        sql = f"SELECT {COLS} FROM {table} WHERE equipment_id = ?"
        params: list = [equipment_id]
        if from_time is not None:
            sql += " AND recorded_at >= ?"
            params.append(_iso(from_time))
        if to_time is not None:
            sql += " AND recorded_at <= ?"
            params.append(_iso(to_time))
        sql += " ORDER BY recorded_at ASC"
        conn = self._connect()
        try:
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
        return [converter(row) for row in rows]
