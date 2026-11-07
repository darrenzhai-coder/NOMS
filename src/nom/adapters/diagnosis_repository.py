"""诊断仓储适配器（F-DIAG-01）。

写 ``diagnosis`` 表，支持 save/get/get_latest/get_by_fault_mode。
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nom.domain.fault import Severity
from nom.ports.clock import Clock

from nom.adapters.fusion import (
    DiagnosisStatus,
    Evidence,
    FusionResult,
    RuleHitEvidence,
)

__all__ = ["DiagnosisRepository"]


def _evidence_to_dict(e: Evidence) -> dict[str, object]:
    """将 Evidence 转为可序列化字典。"""
    return {
        "source": e.source,
        "metric": e.metric,
        "value": e.value,
        "contribution": e.contribution,
        "description": e.description,
    }


def _rule_hit_to_dict(r: RuleHitEvidence) -> dict[str, object]:
    """将 RuleHitEvidence 转为可序列化字典。"""
    return {
        "rule_id": r.rule_id,
        "rule_version": r.rule_version,
        "fault_hint": r.fault_hint,
        "severity": r.severity.value,
        "value": r.value,
        "threshold": r.threshold,
    }


class DiagnosisRepository:
    """诊断仓储（写 ``diagnosis`` 表）。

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

    def save(self, result: FusionResult) -> None:
        """INSERT 诊断结果。"""

        now_iso = self._clock.now_utc().isoformat()

        def _op(conn):
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO diagnosis (equipment_id, observed_at, status, anomaly_score,
                                       fault_mode_code, fault_probs, health_score, evidence,
                                       rule_hits, model_version, feature_version, rule_version,
                                       data_source, confidence, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.equipment_id,
                    result.observed_at.isoformat(),
                    result.status.value,
                    result.anomaly_score,
                    result.fault_mode_code,
                    json.dumps(result.fault_probs) if result.fault_probs else None,
                    result.health_score,
                    json.dumps([_evidence_to_dict(e) for e in result.evidence]),
                    json.dumps([_rule_hit_to_dict(r) for r in result.rule_hits]),
                    result.model_version,
                    result.feature_version,
                    result.rule_version,
                    result.data_source,
                    result.confidence,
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

    def get(self, eq_id: str, observed_at: datetime) -> FusionResult | None:
        """查询指定时刻的诊断结果。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT status, anomaly_score, fault_mode_code, fault_probs,
                       health_score, evidence, rule_hits, model_version,
                       feature_version, rule_version, data_source, confidence
                FROM diagnosis
                WHERE equipment_id=? AND observed_at=?
                """,
                (eq_id, observed_at.isoformat()),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_result(eq_id, observed_at, row)
        finally:
            conn.close()

    def get_latest(self, eq_id: str, limit: int = 10) -> tuple[FusionResult, ...]:
        """查询最新的诊断结果。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT observed_at, status, anomaly_score, fault_mode_code, fault_probs,
                       health_score, evidence, rule_hits, model_version,
                       feature_version, rule_version, data_source, confidence
                FROM diagnosis
                WHERE equipment_id=?
                ORDER BY observed_at DESC
                LIMIT ?
                """,
                (eq_id, limit),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                obs_str = row[0]
                results.append(self._row_to_result(eq_id, datetime.fromisoformat(obs_str), row[1:]))
            return tuple(results)
        finally:
            conn.close()

    def get_by_fault_mode(self, eq_id: str, fault_code: str) -> tuple[FusionResult, ...]:
        """查询指定故障模式的诊断结果。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT observed_at, status, anomaly_score, fault_mode_code, fault_probs,
                       health_score, evidence, rule_hits, model_version,
                       feature_version, rule_version, data_source, confidence
                FROM diagnosis
                WHERE equipment_id=? AND fault_mode_code=?
                ORDER BY observed_at DESC
                """,
                (eq_id, fault_code),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                obs_str = row[0]
                results.append(self._row_to_result(eq_id, datetime.fromisoformat(obs_str), row[1:]))
            return tuple(results)
        finally:
            conn.close()

    def _row_to_result(self, eq_id: str, observed_at: datetime, row: tuple) -> FusionResult:
        """将数据库行转换为 FusionResult。"""
        (
            status_str,
            anomaly_score,
            fault_mode_code,
            fault_probs_json,
            health_score,
            evidence_json,
            rule_hits_json,
            model_version,
            feature_version,
            rule_version,
            data_source,
            confidence,
        ) = row

        # 解析 evidence
        evidence_list = []
        if evidence_json:
            try:
                ev_data = json.loads(evidence_json)
                for e in ev_data:
                    evidence_list.append(
                        Evidence(
                            source=e.get("source", ""),
                            metric=e.get("metric", ""),
                            value=e.get("value", 0.0),
                            contribution=e.get("contribution", 0.0),
                            description=e.get("description", ""),
                        )
                    )
            except Exception:
                pass

        # 解析 rule_hits
        rule_hits_list = []
        if rule_hits_json:
            try:
                rh_data = json.loads(rule_hits_json)
                for r in rh_data:
                    rule_hits_list.append(
                        RuleHitEvidence(
                            rule_id=r.get("rule_id", ""),
                            rule_version=r.get("rule_version", ""),
                            fault_hint=r.get("fault_hint", ""),
                            severity=Severity(r.get("severity", "info")),
                            value=r.get("value", 0.0),
                            threshold=r.get("threshold", 0.0),
                        )
                    )
            except Exception:
                pass

        # 解析 fault_probs
        fault_probs = None
        if fault_probs_json:
            try:
                fault_probs = json.loads(fault_probs_json)
            except Exception:
                pass

        return FusionResult(
            equipment_id=eq_id,
            observed_at=observed_at,
            status=DiagnosisStatus(status_str),
            anomaly_score=anomaly_score,
            fault_mode_code=fault_mode_code,
            fault_probs=fault_probs,
            health_score=health_score,
            evidence=tuple(evidence_list),
            rule_hits=tuple(rule_hits_list),
            model_version=model_version,
            feature_version=feature_version,
            rule_version=rule_version,
            data_source=data_source,
            confidence=confidence,
        )
