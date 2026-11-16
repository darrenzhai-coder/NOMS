"""特征仓储适配器（F-FEAT-01、C-DATA-02）。

实现 FeatureRepository，负责 feature_set 表的 CRUD 操作。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from nom.adapters.feature_computer import FeatureSet, FeatureVector
from nom.ports.clock import Clock

__all__ = [
    "FeatureRepository",
]


class FeatureRepository:
    """特征仓储（写 ``feature_set`` 表）。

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

    def save(self, features: FeatureSet) -> None:
        """UPSERT 特征集。"""

        now_iso = self._clock.now_utc().isoformat()

        def _op(conn):
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO feature_set (equipment_id, observed_at, feature_version, payload, sha256,
                                         created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(equipment_id, observed_at)
                DO UPDATE SET feature_version=excluded.feature_version,
                              payload=excluded.payload,
                              sha256=excluded.sha256,
                              updated_at=excluded.updated_at
                """,
                (
                    features.equipment_id,
                    features.observed_at.isoformat(),
                    features.feature_version,
                    json.dumps(features.to_payload(), ensure_ascii=False),
                    features.sha256,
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

    def get(self, eq_id: str, observed_at: datetime) -> FeatureSet | None:
        """查询指定时刻的特征集。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT feature_version, payload, sha256
                FROM feature_set
                WHERE equipment_id=? AND observed_at=?
                """,
                (eq_id, observed_at.isoformat()),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            version, payload_json, sha256 = row
            payload = json.loads(payload_json)
            vectors = tuple(FeatureVector.from_json(v) for v in payload["vectors"])
            return FeatureSet(
                equipment_id=eq_id,
                observed_at=observed_at,
                feature_version=version,
                vectors=vectors,
                sensor_ids=tuple(payload["sensor_ids"]),
                window_seconds=payload["window_seconds"],
                sha256=sha256,
            )
        finally:
            conn.close()

    def get_latest(self, eq_id: str, limit: int = 10) -> tuple[FeatureSet, ...]:
        """查询最新的特征集。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT observed_at, feature_version, payload, sha256
                FROM feature_set
                WHERE equipment_id=?
                ORDER BY observed_at DESC
                LIMIT ?
                """,
                (eq_id, limit),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                obs_str, version, payload_json, sha256 = row
                payload = json.loads(payload_json)
                vectors = tuple(FeatureVector.from_json(v) for v in payload["vectors"])
                results.append(
                    FeatureSet(
                        equipment_id=eq_id,
                        observed_at=datetime.fromisoformat(obs_str),
                        feature_version=version,
                        vectors=vectors,
                        sensor_ids=tuple(payload["sensor_ids"]),
                        window_seconds=payload["window_seconds"],
                        sha256=sha256,
                    )
                )
            return tuple(results)
        finally:
            conn.close()

    def get_version_history(self, eq_id: str) -> tuple[str, ...]:
        """返回所有出现过的 feature_version 列表。"""
        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT DISTINCT feature_version
                FROM feature_set
                WHERE equipment_id=?
                ORDER BY feature_version
                """,
                (eq_id,),
            )
            rows = cursor.fetchall()
            return tuple(row[0] for row in rows)
        finally:
            conn.close()
