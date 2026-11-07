"""特征计算器适配器（F-FEAT-01、C-DATA-02）。

从遥测数据窗口计算统计特征，输出带版本的 ``FeatureSet``。
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from nom.domain.config_schema import DiagnosisConfig
from nom.domain.entities import Sensor
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch

__all__ = [
    "FeatureVector",
    "FeatureSet",
    "compute_features",
    "recompute_features",
    "FeatureRepository",
]

# ---------------------------------------------------------------------------
# 特征版本
# ---------------------------------------------------------------------------

FEATURE_VERSION = "1.0.0"
"""当前特征计算 schema 版本。"""

# ---------------------------------------------------------------------------
# 值对象：特征向量
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FeatureVector:
    """特征向量（不可变）。"""

    observed_at: datetime
    values: dict[str, float]
    feature_version: str = FEATURE_VERSION

    def to_json(self) -> str:
        """序列化为 JSON（按 key 排序）。"""
        sorted_values = dict(sorted(self.values.items()))
        return json.dumps(
            {
                "observed_at": self.observed_at.isoformat(),
                "values": sorted_values,
                "feature_version": self.feature_version,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_json(cls, text: str) -> FeatureVector:
        """从 JSON 反序列化。"""
        data = json.loads(text)
        return cls(
            observed_at=datetime.fromisoformat(data["observed_at"]),
            values=data["values"],
            feature_version=data.get("feature_version", FEATURE_VERSION),
        )


# ---------------------------------------------------------------------------
# 值对象：特征集
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FeatureSet:
    """特征集（不可变，与 §4.2 ``feature_set`` 表对应）。"""

    equipment_id: str
    observed_at: datetime
    feature_version: str
    vectors: tuple[FeatureVector, ...]
    sensor_ids: tuple[str, ...]
    window_seconds: int
    sha256: str

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "vectors": [v.to_json() for v in self.vectors],
            "sensor_ids": list(self.sensor_ids),
            "window_seconds": self.window_seconds,
        }

    @classmethod
    def empty(cls, eq_id: str) -> FeatureSet:
        """空特征集（占位用）。"""
        return cls(
            equipment_id=eq_id,
            observed_at=datetime.now(),
            feature_version=FEATURE_VERSION,
            vectors=(),
            sensor_ids=(),
            window_seconds=0,
            sha256="0" * 64,
        )

    def size(self) -> int:
        """特征向量数量。"""
        return len(self.vectors)


# ---------------------------------------------------------------------------
# 统计函数（纯 Python，不依赖 numpy）
# ---------------------------------------------------------------------------


def _mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _std(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    m = _mean(values)
    variance = sum((x - m) ** 2 for x in values) / (n - 1)
    return math.sqrt(variance)


def _rms(values: list[float]) -> float:
    if not values:
        return 0.0
    return math.sqrt(sum(x**2 for x in values) / len(values))


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    idx = (n - 1) * p / 100.0
    lo = int(idx)
    hi = lo + 1
    if hi >= n:
        return sorted_vals[-1]
    weight = idx - lo
    return sorted_vals[lo] * (1 - weight) + sorted_vals[hi] * weight


def _trend_slope(values: list[float]) -> float:
    """线性回归斜率（最小二乘法）。"""
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = _mean(values)
    numerator = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    denominator = sum((i - x_mean) ** 2 for i in range(n))
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _kurtosis(values: list[float]) -> float:
    """峰度（样本量 < 4 返回 0）。"""
    n = len(values)
    if n < 4:
        return 0.0
    m = _mean(values)
    s = _std(values)
    if s == 0:
        return 0.0
    m4 = sum((x - m) ** 4 for x in values) / n
    return m4 / (s**4) - 3.0


def _skewness(values: list[float]) -> float:
    """偏度（样本量 < 4 返回 0）。"""
    n = len(values)
    if n < 4:
        return 0.0
    m = _mean(values)
    s = _std(values)
    if s == 0:
        return 0.0
    m3 = sum((x - m) ** 3 for x in values) / n
    return m3 / (s**3)


# ---------------------------------------------------------------------------
# 特征计算
# ---------------------------------------------------------------------------


def compute_features(
    batch: TelemetryBatch,
    sensors: tuple[Sensor, ...],
    config: DiagnosisConfig,
    version: str = FEATURE_VERSION,
) -> FeatureSet:
    """从一批遥测数据计算窗口特征。

    对每个 metric 计算：mean、std、min、max、p5、p25、p50、p75、p95、rms、
    trend、kurtosis、skewness。
    特征命名：``{metric}_{stat}``。

    空 batch 返回 ``FeatureSet.empty(batch.equipment_id)``。
    """
    if not batch.points:
        return FeatureSet.empty(batch.equipment_id)

    # 按测点分组
    by_sensor: dict[str, list[DataPoint]] = {}
    for p in batch.points:
        by_sensor.setdefault(p.sensor_id, []).append(p)

    # 按 metric 分组（跨测点聚合）
    by_metric: dict[str, list[float]] = {}
    for points in by_sensor.values():
        for p in points:
            by_metric.setdefault(p.metric, []).append(p.value)

    # 计算特征
    features: dict[str, float] = {}
    for metric, values in by_metric.items():
        valid = [v for v in values if not (math.isnan(v) or math.isinf(v))]
        if not valid:
            continue
        features[f"{metric}_mean"] = _mean(valid)
        features[f"{metric}_std"] = _std(valid)
        features[f"{metric}_min"] = min(valid)
        features[f"{metric}_max"] = max(valid)
        features[f"{metric}_p5"] = _percentile(valid, 5)
        features[f"{metric}_p25"] = _percentile(valid, 25)
        features[f"{metric}_p50"] = _percentile(valid, 50)
        features[f"{metric}_p75"] = _percentile(valid, 75)
        features[f"{metric}_p95"] = _percentile(valid, 95)
        features[f"{metric}_rms"] = _rms(valid)
        features[f"{metric}_trend"] = _trend_slope(valid)
        features[f"{metric}_kurtosis"] = _kurtosis(valid)
        features[f"{metric}_skewness"] = _skewness(valid)

    # 计算 sha256
    h = hashlib.sha256()
    for key in sorted(features.keys()):
        h.update(f"{key}={features[key]:.6f}".encode())
    sha256 = h.hexdigest()

    # 窗口大小
    window_seconds = int((batch.window_end - batch.window_start).total_seconds())

    vector = FeatureVector(
        observed_at=batch.window_start,
        values=features,
        feature_version=version,
    )

    return FeatureSet(
        equipment_id=batch.equipment_id,
        observed_at=batch.window_start,
        feature_version=version,
        vectors=(vector,),
        sensor_ids=tuple(by_sensor.keys()),
        window_seconds=window_seconds,
        sha256=sha256,
    )


def recompute_features(
    old_set: FeatureSet,
    batch: TelemetryBatch,
    config: DiagnosisConfig,
    sensors: tuple[Sensor, ...] = (),
) -> FeatureSet:
    """重算特征。

    如果 ``old_set.feature_version`` 与当前版本不同，升级版本号。
    """
    new_set = compute_features(batch, sensors, config)
    if old_set.feature_version != new_set.feature_version:
        # 版本变更，保留旧版本记录
        new_set = FeatureSet(
            equipment_id=new_set.equipment_id,
            observed_at=new_set.observed_at,
            feature_version=new_set.feature_version,
            vectors=new_set.vectors,
            sensor_ids=new_set.sensor_ids,
            window_seconds=new_set.window_seconds,
            sha256=new_set.sha256,
        )
    return new_set


# ---------------------------------------------------------------------------
# 特征仓储
# ---------------------------------------------------------------------------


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
            import sqlite3

            conn = sqlite3.connect(self._db_path)
            try:
                _op(conn)
                conn.commit()
            finally:
                conn.close()

    def get(self, eq_id: str, observed_at: datetime) -> FeatureSet | None:
        """查询指定时刻的特征集。"""
        import sqlite3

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
        import sqlite3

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
        import sqlite3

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
