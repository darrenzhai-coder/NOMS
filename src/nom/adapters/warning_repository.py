"""预警仓储适配器（F-WARN-01/02）。

写 ``warning`` 表，支持 save/get/get_active/get_by_equipment/acknowledge/resolve/get_stats。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nom.ports.clock import Clock

from nom.adapters.warning_engine import (
    Warning,
    WarningStatus,
    WarningType,
    acknowledge_warning,
    resolve_warning,
)
from nom.domain.fault import Severity

__all__ = ["WarningRepository"]


class WarningRepository:
    """预警仓储（写 ``warning`` 表）。

    写队列可选，不注入时直接写（同步测试模式）。
    """

    __slots__ = ("_db_path", "_clock", "_write_queue")

    def __init__(
        self,
        db_path: Path,
        clock: Clock,
        write_queue=None,
    ) -> None:
        self._db_path = db_path
        self._clock = clock
        self._write_queue = write_queue

    def save(self, warning: Warning) -> None:
        """UPSERT 预警。"""

        now_iso = self._clock.now_utc().isoformat()

        def _op(conn):
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO warning (id, equipment_id, fault_mode_code, level, type,
                                     status, rule_id, rule_version, value, threshold,
                                     first_seen_at, last_seen_at, handled_by, handled_at,
                                     handle_note, count, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    last_seen_at = excluded.last_seen_at,
                    count = excluded.count,
                    handled_by = excluded.handled_by,
                    handled_at = excluded.handled_at,
                    handle_note = excluded.handle_note,
                    updated_at = excluded.updated_at
                """,
                (
                    warning.id,
                    warning.equipment_id,
                    warning.fault_mode_code,
                    warning.level.value,
                    warning.type.value,
                    warning.status.value,
                    warning.rule_id,
                    warning.rule_version,
                    warning.value,
                    warning.threshold,
                    warning.first_seen_at.isoformat() if warning.first_seen_at else None,
                    warning.last_seen_at.isoformat() if warning.last_seen_at else None,
                    warning.handled_by,
                    warning.handled_at.isoformat() if warning.handled_at else None,
                    warning.handle_note,
                    warning.count,
                    now_iso,
                    now_iso,
                ),
            )

        if self._write_queue is not None:
            self._write_queue.submit(_op)
        else:
            conn = sqlite3.connect(self._db_path)
            try:
                _op(conn)
                conn.commit()
            finally:
                conn.close()

    def get(self, warning_id: str) -> Warning | None:
        """查询预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, fault_mode_code, level, type, status,
                       rule_id, rule_version, value, threshold, first_seen_at,
                       last_seen_at, handled_by, handled_at, handle_note, count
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

    def get_active(self) -> tuple[Warning, ...]:
        """查询所有 ACTIVE 预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, fault_mode_code, level, type, status,
                       rule_id, rule_version, value, threshold, first_seen_at,
                       last_seen_at, handled_by, handled_at, handle_note, count
                FROM warning WHERE status = 'active'
                """
            )
            rows = cursor.fetchall()
            return tuple(self._row_to_warning(row) for row in rows)
        finally:
            conn.close()

    def get_by_equipment(self, eq_id: str) -> tuple[Warning, ...]:
        """查询设备的所有预警。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, equipment_id, fault_mode_code, level, type, status,
                       rule_id, rule_version, value, threshold, first_seen_at,
                       last_seen_at, handled_by, handled_at, handle_note, count
                FROM warning WHERE equipment_id = ?
                ORDER BY last_seen_at DESC
                """,
                (eq_id,),
            )
            rows = cursor.fetchall()
            return tuple(self._row_to_warning(row) for row in rows)
        finally:
            conn.close()

    def acknowledge(self, warning_id: str, handled_by: str, note: str) -> Warning | None:
        """确认预警。"""
        warning = self.get(warning_id)
        if warning is None:
            return None
        updated = acknowledge_warning(warning, handled_by, note)
        self.save(updated)
        return updated

    def resolve(self, warning_id: str, handled_by: str, note: str) -> Warning | None:
        """解决预警。"""
        warning = self.get(warning_id)
        if warning is None:
            return None
        updated = resolve_warning(warning, handled_by, note)
        self.save(updated)
        return updated

    def get_stats(self) -> dict[str, int]:
        """按 level 统计 ACTIVE 预警数。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT level, COUNT(*)
                FROM warning WHERE status = 'active'
                GROUP BY level
                """
            )
            rows = cursor.fetchall()
            return {row[0]: row[1] for row in rows}
        finally:
            conn.close()

    def _row_to_warning(self, row: tuple) -> Warning:
        """将数据库行转换为 Warning。"""
        (
            wid,
            eq_id,
            fault_code,
            level_str,
            type_str,
            status_str,
            rule_id,
            rule_version,
            value,
            threshold,
            first_seen_str,
            last_seen_str,
            handled_by,
            handled_at_str,
            handle_note,
            count,
        ) = row
        return Warning(
            id=wid,
            equipment_id=eq_id,
            fault_mode_code=fault_code,
            level=Severity(level_str),
            type=WarningType(type_str),
            status=WarningStatus(status_str),
            rule_id=rule_id,
            rule_version=rule_version,
            value=value,
            threshold=threshold,
            first_seen_at=datetime.fromisoformat(first_seen_str) if first_seen_str else None,
            last_seen_at=datetime.fromisoformat(last_seen_str) if last_seen_str else None,
            handled_by=handled_by,
            handled_at=datetime.fromisoformat(handled_at_str) if handled_at_str else None,
            handle_note=handle_note,
            count=count,
        )
