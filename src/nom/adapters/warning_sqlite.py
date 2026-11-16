"""预警仓储 SQLite 适配器（F-WARN-02）。

实现 WarningRepository 端口，写 warning 表。
支持 save/get/get_active/get_by_equipment/acknowledge/silence/resolve/add_feedback。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nom.adapters.warning_sqlite_schema import ensure_warning_table
from nom.domain.warning import WarningRecord, WarningStatus
from nom.ports.clock import Clock

__all__ = ["SqliteWarningRepository"]


@dataclass
class SqliteWarningRepository:
    """预警仓储的 SQLite 实现（F-WARN-02）。

    写队列可选，不注入时直接写（同步测试模式）。
    """

    _db_path: Path
    _clock: Clock
    _write_queue: object | None = None

    def __post_init__(self) -> None:
        # 确保表存在
        self._ensure_table()

    def _ensure_table(self) -> None:
        """创建 warning 表（如果不存在）并补建本适配器所需索引。

        具体 DDL 与列检测拆入 ``warning_sqlite_schema``（单文件行数约束）。
        """
        ensure_warning_table(self._db_path)

    # ---- CRUD ----

    def save(self, warning: WarningRecord) -> None:
        """UPSERT 预警。"""

        def _op(conn):
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO warning (
                    id, equipment_id, sensor_id, type, severity, message, status,
                    created_at, acknowledged_at, acknowledged_by,
                    feedback, feedback_at, feedback_by
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    acknowledged_at = excluded.acknowledged_at,
                    acknowledged_by = excluded.acknowledged_by,
                    feedback = excluded.feedback,
                    feedback_at = excluded.feedback_at,
                    feedback_by = excluded.feedback_by
                """,
                (
                    warning.id,
                    warning.equipment_id,
                    warning.sensor_id,
                    warning.type,
                    warning.severity,
                    warning.message,
                    warning.status.value,
                    warning.created_at.isoformat() if warning.created_at else None,
                    warning.acknowledged_at.isoformat() if warning.acknowledged_at else None,
                    warning.acknowledged_by,
                    warning.feedback,
                    warning.feedback_at.isoformat() if warning.feedback_at else None,
                    warning.feedback_by,
                ),
            )

        if self._write_queue is not None:
            # 单写者模式：提交到写队列
            self._write_queue.submit(_op)  # type: ignore[attr-defined]
        else:
            conn = sqlite3.connect(self._db_path)
            try:
                _op(conn)
                conn.commit()
            finally:
                conn.close()

    def get(self, warning_id: str) -> WarningRecord | None:
        """查询预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, sensor_id, type, severity, message, status,
                       created_at, acknowledged_at, acknowledged_by,
                       feedback, feedback_at, feedback_by
                FROM warning WHERE id = ?
                """,
                (warning_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_warning(row)
        finally:
            conn.close()

    def get_all(self) -> list[WarningRecord]:
        """查询所有预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, sensor_id, type, severity, message, status,
                       created_at, acknowledged_at, acknowledged_by,
                       feedback, feedback_at, feedback_by
                FROM warning ORDER BY created_at DESC
                """
            )
            rows = cursor.fetchall()
            return [self._row_to_warning(row) for row in rows]
        finally:
            conn.close()

    def get_active(self) -> list[WarningRecord]:
        """查询所有 ACTIVE 预警。"""
        return self.get_by_status(WarningStatus.ACTIVE)

    def get_by_equipment(self, equipment_id: str) -> list[WarningRecord]:
        """查询设备的所有预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, sensor_id, type, severity, message, status,
                       created_at, acknowledged_at, acknowledged_by,
                       feedback, feedback_at, feedback_by
                FROM warning WHERE equipment_id = ?
                ORDER BY created_at DESC
                """,
                (equipment_id,),
            )
            rows = cursor.fetchall()
            return [self._row_to_warning(row) for row in rows]
        finally:
            conn.close()

    def get_by_sensor(self, sensor_id: str) -> list[WarningRecord]:
        """查询测点的所有预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, sensor_id, type, severity, message, status,
                       created_at, acknowledged_at, acknowledged_by,
                       feedback, feedback_at, feedback_by
                FROM warning WHERE sensor_id = ?
                ORDER BY created_at DESC
                """,
                (sensor_id,),
            )
            rows = cursor.fetchall()
            return [self._row_to_warning(row) for row in rows]
        finally:
            conn.close()

    def get_by_status(self, status: WarningStatus) -> list[WarningRecord]:
        """按状态查询预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, sensor_id, type, severity, message, status,
                       created_at, acknowledged_at, acknowledged_by,
                       feedback, feedback_at, feedback_by
                FROM warning WHERE status = ?
                ORDER BY created_at DESC
                """,
                (status.value,),
            )
            rows = cursor.fetchall()
            return [self._row_to_warning(row) for row in rows]
        finally:
            conn.close()

    def get_by_severity(self, severity: str) -> list[WarningRecord]:
        """按严重性查询预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, sensor_id, type, severity, message, status,
                       created_at, acknowledged_at, acknowledged_by,
                       feedback, feedback_at, feedback_by
                FROM warning WHERE severity = ?
                ORDER BY created_at DESC
                """,
                (severity,),
            )
            rows = cursor.fetchall()
            return [self._row_to_warning(row) for row in rows]
        finally:
            conn.close()

    def get_by_time_range(
        self,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
    ) -> list[WarningRecord]:
        """按时间范围查询预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            where_parts = []
            params: list[str] = []
            if from_time is not None:
                where_parts.append("created_at >= ?")
                params.append(from_time.isoformat())
            if to_time is not None:
                where_parts.append("created_at <= ?")
                params.append(to_time.isoformat())
            where_clause = " AND ".join(where_parts) if where_parts else "1=1"
            cursor.execute(
                f"""
                SELECT id, equipment_id, sensor_id, type, severity, message, status,
                       created_at, acknowledged_at, acknowledged_by,
                       feedback, feedback_at, feedback_by
                FROM warning WHERE {where_clause}
                ORDER BY created_at DESC
                """,
                params,
            )
            rows = cursor.fetchall()
            return [self._row_to_warning(row) for row in rows]
        finally:
            conn.close()

    # ---- 状态转换 ----

    def acknowledge(self, warning_id: str, by: str) -> WarningRecord | None:
        """确认预警。"""
        warning = self.get(warning_id)
        if warning is None:
            return None
        updated = warning.acknowledge(by, self._clock)
        self.save(updated)
        return updated

    def silence(self, warning_id: str) -> WarningRecord | None:
        """静默预警。"""
        warning = self.get(warning_id)
        if warning is None:
            return None
        updated = warning.silence(self._clock)
        self.save(updated)
        return updated

    def resolve(self, warning_id: str) -> WarningRecord | None:
        """解决预警。"""
        warning = self.get(warning_id)
        if warning is None:
            return None
        updated = warning.resolve(self._clock)
        self.save(updated)
        return updated

    def reactivate(self, warning_id: str) -> WarningRecord | None:
        """重新激活预警。"""
        warning = self.get(warning_id)
        if warning is None:
            return None
        updated = warning.reactivate(self._clock)
        self.save(updated)
        return updated

    # ---- 评估反馈 ----

    def add_feedback(self, warning_id: str, content: str, by: str) -> WarningRecord | None:
        """添加评估反馈。"""
        warning = self.get(warning_id)
        if warning is None:
            return None
        updated = warning.add_feedback(content, by, self._clock)
        self.save(updated)
        return updated

    # ---- 汇总统计 ----

    def count_by_status(self) -> dict[str, int]:
        """按状态统计预警数。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT status, COUNT(*) FROM warning GROUP BY status
                """
            )
            rows = cursor.fetchall()
            return {row[0]: row[1] for row in rows}
        finally:
            conn.close()

    def count_by_severity(self) -> dict[str, int]:
        """按严重性统计预警数。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT severity, COUNT(*) FROM warning GROUP BY severity
                """
            )
            rows = cursor.fetchall()
            return {row[0]: row[1] for row in rows}
        finally:
            conn.close()

    def count_by_type(self) -> dict[str, int]:
        """按类型统计预警数。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT type, COUNT(*) FROM warning GROUP BY type
                """
            )
            rows = cursor.fetchall()
            return {row[0]: row[1] for row in rows}
        finally:
            conn.close()

    # ---- 内部方法 ----

    def _row_to_warning(self, row: tuple) -> WarningRecord:
        """将数据库行转换为 WarningRecord。"""
        (
            wid,
            eq_id,
            sensor_id,
            wtype,
            severity,
            message,
            status_str,
            created_str,
            ack_at_str,
            ack_by,
            feedback,
            fb_at_str,
            fb_by,
        ) = row
        return WarningRecord(
            id=wid,
            equipment_id=eq_id,
            sensor_id=sensor_id,
            type=wtype,
            severity=severity,
            message=message,
            status=WarningStatus(status_str),
            created_at=datetime.fromisoformat(created_str) if created_str else None,
            acknowledged_at=datetime.fromisoformat(ack_at_str) if ack_at_str else None,
            acknowledged_by=ack_by,
            feedback=feedback,
            feedback_at=datetime.fromisoformat(fb_at_str) if fb_at_str else None,
            feedback_by=fb_by,
        )
