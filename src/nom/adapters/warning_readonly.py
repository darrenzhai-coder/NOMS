"""预警只读查询仓储（D-03、ADR-0006 §2/§3）。

``nom-api`` / ``nom-rules`` / ``nom-model`` / ``nom-report`` 不得持有可能写入
的连接；本模块只提供 ``mode=ro`` 查询，写路径由
``nom.services.forwarding.ForwardingWarningRepository`` 转发到 ``nom-writer``。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from nom.db.engine import connect_readonly
from nom.domain.warning import WarningRecord, WarningStatus

__all__ = ["ReadonlyWarningRepository"]

_COLUMNS = (
    "id, equipment_id, sensor_id, type, severity, message, status, "
    "created_at, acknowledged_at, acknowledged_by, feedback, feedback_at, feedback_by"
)


class ReadonlyWarningRepository:
    """预警只读查询（不创建表、不写入）。"""

    __slots__ = ("_db_path",)

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def get(self, warning_id: str) -> WarningRecord | None:
        return self._one(f"SELECT {_COLUMNS} FROM warning WHERE id = ?", (warning_id,))

    def get_all(self) -> list[WarningRecord]:
        return self._many(f"SELECT {_COLUMNS} FROM warning ORDER BY created_at DESC", ())

    def get_active(self) -> list[WarningRecord]:
        return self.get_by_status(WarningStatus.ACTIVE)

    def get_by_equipment(self, equipment_id: str) -> list[WarningRecord]:
        return self._many(
            f"SELECT {_COLUMNS} FROM warning WHERE equipment_id = ? ORDER BY created_at DESC",
            (equipment_id,),
        )

    def get_by_sensor(self, sensor_id: str) -> list[WarningRecord]:
        return self._many(
            f"SELECT {_COLUMNS} FROM warning WHERE sensor_id = ? ORDER BY created_at DESC",
            (sensor_id,),
        )

    def get_by_status(self, status: WarningStatus) -> list[WarningRecord]:
        return self._many(
            f"SELECT {_COLUMNS} FROM warning WHERE status = ? ORDER BY created_at DESC",
            (status.value,),
        )

    def get_by_severity(self, severity: str) -> list[WarningRecord]:
        return self._many(
            f"SELECT {_COLUMNS} FROM warning WHERE severity = ? ORDER BY created_at DESC",
            (severity,),
        )

    def get_by_time_range(
        self,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[WarningRecord]:
        clauses: list[str] = []
        params: list[str] = []
        if from_time is not None:
            clauses.append("created_at >= ?")
            params.append(from_time.isoformat())
        if to_time is not None:
            clauses.append("created_at <= ?")
            params.append(to_time.isoformat())
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        return self._many(
            f"SELECT {_COLUMNS} FROM warning{where} ORDER BY created_at DESC", tuple(params)
        )

    def count_by_status(self) -> dict[str, int]:
        return self._counts("status")

    def count_by_severity(self) -> dict[str, int]:
        return self._counts("severity")

    def count_by_type(self) -> dict[str, int]:
        return self._counts("type")

    # -- 内部 ----------------------------------------------------------
    def _connect(self):
        return connect_readonly(self._db_path)

    def _one(self, sql: str, params: tuple[object, ...]) -> WarningRecord | None:
        if not self._db_path.is_file():
            return None
        connection = self._connect()
        try:
            row = connection.execute(sql, params).fetchone()
        finally:
            connection.close()
        return _row_to_warning(tuple(row)) if row else None

    def _many(self, sql: str, params: tuple[object, ...]) -> list[WarningRecord]:
        if not self._db_path.is_file():
            return []
        connection = self._connect()
        try:
            rows = connection.execute(sql, params).fetchall()
        finally:
            connection.close()
        return [_row_to_warning(tuple(row)) for row in rows]

    def _counts(self, column: str) -> dict[str, int]:
        if not self._db_path.is_file():
            return {}
        connection = self._connect()
        try:
            rows = connection.execute(f"SELECT {column}, COUNT(*) FROM warning GROUP BY {column}")
            result = rows.fetchall()
        finally:
            connection.close()
        return {str(row[0]): int(row[1]) for row in result}


def _row_to_warning(row: tuple[object, ...]) -> WarningRecord:
    """数据库行 → 领域记录。"""
    return WarningRecord(
        id=str(row[0]),
        equipment_id=str(row[1]),
        sensor_id=str(row[2]),
        type=str(row[3]),
        severity=str(row[4]),
        message=str(row[5]),
        status=WarningStatus(str(row[6])),
        created_at=_iso(row[7]),
        acknowledged_at=_iso(row[8]),
        acknowledged_by=str(row[9] or ""),
        feedback=str(row[10]) if row[10] is not None else None,
        feedback_at=_iso(row[11]),
        feedback_by=str(row[12] or ""),
    )


def _iso(value: object) -> datetime | None:
    return datetime.fromisoformat(str(value)) if value else None
