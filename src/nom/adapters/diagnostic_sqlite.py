"""诊断结果 SQLite 仓储（F-DIAG-01）。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any

from nom.domain.fault import FaultMode, Severity
from nom.domain.fault_localization import (
    DiagnosticRepository,
    EvidenceItem,
    FaultLocalizationResult,
)
from nom.domain.fmea import FmeaEntry


class SqliteDiagnosticRepository(DiagnosticRepository):
    """SQLite 实现的诊断结果仓储。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS diagnostic_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                equipment_id TEXT NOT NULL,
                sensor_id TEXT NOT NULL,
                fault_mode_code TEXT NOT NULL,
                fault_mode_name TEXT NOT NULL,
                fault_mode_severity TEXT NOT NULL,
                fmea_code TEXT,
                fmea_failure_mode TEXT,
                location TEXT NOT NULL,
                confidence REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'confirmed',
                evidence_json TEXT NOT NULL,
                rule_version TEXT NOT NULL,
                generated_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                CHECK (confidence >= 0.0 AND confidence <= 1.0),
                CHECK (status IN ('confirmed', 'uncertain', 'insufficient'))
            )
        """)
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_diag_equip ON diagnostic_results(equipment_id)"
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_diag_sensor ON diagnostic_results(sensor_id)"
        )
        self._conn.commit()

    def save(self, result: FaultLocalizationResult) -> None:
        evidence_json = json.dumps(
            [
                {"source": e.source, "key": e.key, "value": e.value, "weight": e.weight}
                for e in result.evidence
            ],
            ensure_ascii=False,
        )
        self._conn.execute(
            """
            INSERT INTO diagnostic_results
            (equipment_id, sensor_id, fault_mode_code, fault_mode_name, fault_mode_severity,
             fmea_code, fmea_failure_mode, location, confidence, status, evidence_json,
             rule_version, generated_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                result.equipment_id,
                result.sensor_id,
                result.fault_mode.code,
                result.fault_mode.name_zh,
                result.fault_mode.severity.value,
                result.fmea_entry.code if result.fmea_entry else None,
                result.fault_mode.name_zh if result.fmea_entry else None,
                result.location,
                result.confidence,
                result.status,
                evidence_json,
                result.rule_version,
                result.generated_at.isoformat(),
                datetime.utcnow().isoformat(),
            ),
        )
        self._conn.commit()

    def get_by_equipment(
        self, equipment_id: str, *, limit: int = 50
    ) -> list[FaultLocalizationResult]:
        cursor = self._conn.execute(
            """
            SELECT equipment_id, sensor_id, fault_mode_code, fault_mode_name, fault_mode_severity,
                   fmea_code, fmea_failure_mode, location, confidence, status, evidence_json,
                   rule_version, generated_at
            FROM diagnostic_results
            WHERE equipment_id = ?
            ORDER BY generated_at DESC
            LIMIT ?
        """,
            (equipment_id, limit),
        )
        return [_row_to_result(row) for row in cursor.fetchall()]

    def get_by_sensor(self, sensor_id: str, *, limit: int = 50) -> list[FaultLocalizationResult]:
        cursor = self._conn.execute(
            """
            SELECT equipment_id, sensor_id, fault_mode_code, fault_mode_name, fault_mode_severity,
                   fmea_code, fmea_failure_mode, location, confidence, status, evidence_json,
                   rule_version, generated_at
            FROM diagnostic_results
            WHERE sensor_id = ?
            ORDER BY generated_at DESC
            LIMIT ?
        """,
            (sensor_id, limit),
        )
        return [_row_to_result(row) for row in cursor.fetchall()]


def _row_to_result(row: tuple[Any, ...]) -> FaultLocalizationResult:
    (
        equipment_id,
        sensor_id,
        code,
        name,
        severity_name,
        fmea_code,
        fmea_failure_mode,
        location,
        confidence,
        status,
        evidence_json,
        rule_version,
        generated_at_str,
    ) = row
    evidence = tuple(EvidenceItem(**e) for e in json.loads(evidence_json))
    # 构造最小 FaultMode（不依赖完整 catalog）
    severity = Severity(severity_name)
    fault_mode = FaultMode(
        code=code,
        name_zh=name,
        applicable_categories=frozenset(),
        symptoms=(),
        causes=(),
        actions=(),
        severity=severity,
    )
    fmea_entry = None
    if fmea_code:
        fmea_entry = FmeaEntry(
            code=fmea_code,
            equipment_type="UNKNOWN",
            failure_mode=fmea_failure_mode or "未指定",
            failure_cause="待分析",
            failure_effect="待评估",
            detection_method="待定",
            sensor_mapping=(),
            severity=5,
            occurrence=5,
            detection=5,
            status="approved",
            content_sha256="a" * 64,
        )
    return FaultLocalizationResult(
        equipment_id=equipment_id,
        sensor_id=sensor_id,
        fault_mode=fault_mode,
        fmea_entry=fmea_entry,
        location=location,
        confidence=confidence,
        evidence=evidence,
        rule_version=rule_version,
        generated_at=datetime.fromisoformat(generated_at_str),
        status=status,
    )
