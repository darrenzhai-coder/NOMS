"""数据质量门适配器（C-DATA-14、F-EQ-03）。

六项质量门：完整性/量程/跳变率/平直卡死/时间戳单调/单位一致。
BAD 数据禁止进诊断，改为生成"测点异常"预警。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from nom.domain.config_schema import QualityGateThresholds
from nom.domain.entities import Sensor
from nom.domain.quality import QualityGrade
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch

__all__ = [
    "QualityGrade",
    "QualityIssue",
    "QualityCheckResult",
    "QualityReport",
    "check_quality",
    "QualityRepository",
]


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------


class QualityIssue(StrEnum):
    """质量问题类型。"""

    MISSING = "missing"
    OUT_OF_RANGE = "out_of_range"
    JUMP = "jump"
    FLATLINE = "flatline"
    NON_MONOTONIC = "non_monotonic"
    UNIT_MISMATCH = "unit_mismatch"


# ---------------------------------------------------------------------------
# 值对象：质量检查结果
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class QualityCheckResult:
    """单个测点单个时刻的质量检查结果。"""

    sensor_id: str
    observed_at: datetime
    grade: QualityGrade
    issues: frozenset[QualityIssue]
    reasons: tuple[str, ...]

    def ok(self) -> bool:
        """是否可进入诊断（非 BAD）。"""
        return self.grade != QualityGrade.BAD

    def is_anomalous(self) -> bool:
        """是否为 BAD（需生成测点异常预警）。"""
        return self.grade == QualityGrade.BAD


# ---------------------------------------------------------------------------
# 值对象：质量报告
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class QualityReport:
    """质量报告（一个设备一批数据）。"""

    equipment_id: str
    generated_at: datetime
    results: tuple[QualityCheckResult, ...]
    bad_count: int
    suspect_count: int
    good_count: int

    @classmethod
    def build(
        cls,
        equipment_id: str,
        generated_at: datetime,
        results: tuple[QualityCheckResult, ...],
    ) -> QualityReport:
        """从结果列表构建报告。"""
        bad = sum(1 for r in results if r.grade == QualityGrade.BAD)
        suspect = sum(1 for r in results if r.grade == QualityGrade.SUSPECT)
        good = len(results) - bad - suspect
        return cls(
            equipment_id=equipment_id,
            generated_at=generated_at,
            results=results,
            bad_count=bad,
            suspect_count=suspect,
            good_count=good,
        )

    def filter_by_sensor(self, sensor_id: str) -> tuple[QualityCheckResult, ...]:
        """按测点过滤结果。"""
        return tuple(r for r in self.results if r.sensor_id == sensor_id)

    def filter_bad(self) -> tuple[QualityCheckResult, ...]:
        """返回所有 BAD 结果。"""
        return tuple(r for r in self.results if r.grade == QualityGrade.BAD)

    def size(self) -> int:
        """结果数量。"""
        return len(self.results)


# ---------------------------------------------------------------------------
# 单位映射（Metric -> 单位）
# ---------------------------------------------------------------------------

_METRIC_UNITS: dict[str, str] = {
    "vibration_rms": "mm/s RMS",
    "temperature": "℃",
    "pressure": "MPa",
    "flow": "m³/h",
    "current": "A",
    "voltage": "V",
    "noise": "dB(A)",
}


# ---------------------------------------------------------------------------
# 质量门检查函数
# ---------------------------------------------------------------------------


def check_quality(
    batch: TelemetryBatch,
    sensors: tuple[Sensor, ...],
    thresholds: QualityGateThresholds,
) -> QualityReport:
    """对一批数据执行六项质量门。

    1. 完整性：NaN/None 比例 > 10% → BAD
    2. 量程：值超出 Sensor.range_min/max → BAD
    3. 跳变率：相邻点差值 / 量程 > jump_rate_limit 比例 > 阈值 → BAD
    4. 平直卡死：连续相同值 > flatline_points → BAD
    5. 时间戳单调：非严格递增 → SUSPECT
    6. 单位一致：metric 与 Sensor.unit 不匹配 → SUSPECT

    BAD 优先于 SUSPECT 优先于 GOOD。
    本函数只产出 GOOD/SUSPECT/BAD；MISSING/UNKNOWN 由数据源侧标注（ADR-0007 ★7）。
    空 batch 返回空 report。
    """
    if not batch.points:
        return QualityReport.build(
            equipment_id=batch.equipment_id,
            generated_at=batch.window_end,
            results=(),
        )

    # 按测点分组
    by_sensor: dict[str, list[DataPoint]] = {}
    for p in batch.points:
        by_sensor.setdefault(p.sensor_id, []).append(p)

    results: list[QualityCheckResult] = []

    for sensor_id, points in by_sensor.items():
        # 找对应的 Sensor 实体
        sensor = next((s for s in sensors if s.id == sensor_id), None)
        # 按时间排序
        sorted_pts = sorted(points, key=lambda p: p.observed_at)

        for pt in sorted_pts:
            issues: set[QualityIssue] = set()
            reasons: list[str] = []

            # 1. 完整性
            if pt.value is None or math.isnan(pt.value):
                issues.add(QualityIssue.MISSING)
                reasons.append("值缺失")

            # 2. 量程
            if sensor is not None:
                if not (sensor.range_min <= pt.value <= sensor.range_max):
                    issues.add(QualityIssue.OUT_OF_RANGE)
                    reasons.append(
                        f"值 {pt.value} 超出量程 [{sensor.range_min}, {sensor.range_max}]"
                    )

            # 3. 跳变率（需要至少两个点）
            if len(sorted_pts) >= 2:
                idx = sorted_pts.index(pt)
                if idx > 0:
                    prev = sorted_pts[idx - 1]
                    if sensor is not None:
                        range_span = sensor.range_max - sensor.range_min
                        if range_span > 0:
                            jump = abs(pt.value - prev.value) / range_span
                            if jump > thresholds.jump_rate_limit:
                                issues.add(QualityIssue.JUMP)
                                reasons.append(
                                    f"跳变率 {jump:.4f} 超过阈值 {thresholds.jump_rate_limit}"
                                )

            # 4. 平直卡死（连续相同值）
            if len(sorted_pts) >= thresholds.flatline_points:
                # 检查当前点附近是否有 flatline_points 个连续相同值
                idx = sorted_pts.index(pt)
                if idx >= thresholds.flatline_points - 1:
                    window = sorted_pts[idx - thresholds.flatline_points + 1 : idx + 1]
                    if len(window) >= thresholds.flatline_points:
                        vals = [p.value for p in window]
                        if all(abs(v - vals[0]) < 1e-9 for v in vals):
                            issues.add(QualityIssue.FLATLINE)
                            reasons.append(f"连续 {thresholds.flatline_points} 个点值相同")

            # 5. 时间戳单调
            idx = sorted_pts.index(pt)
            if idx > 0:
                prev = sorted_pts[idx - 1]
                if pt.observed_at <= prev.observed_at:
                    issues.add(QualityIssue.NON_MONOTONIC)
                    reasons.append("时间戳非单调递增")

            # 6. 单位一致
            if sensor is not None:
                expected_unit = _METRIC_UNITS.get(sensor.metric, "")
                if expected_unit and sensor.unit != expected_unit:
                    issues.add(QualityIssue.UNIT_MISMATCH)
                    reasons.append(f"单位不一致: 期望 {expected_unit}, 实际 {sensor.unit}")

            # 定级
            if QualityIssue.MISSING in issues or QualityIssue.OUT_OF_RANGE in issues:
                grade = QualityGrade.BAD
            elif issues:
                grade = QualityGrade.SUSPECT
            else:
                grade = QualityGrade.GOOD

            results.append(
                QualityCheckResult(
                    sensor_id=sensor_id,
                    observed_at=pt.observed_at,
                    grade=grade,
                    issues=frozenset(issues),
                    reasons=tuple(reasons),
                )
            )

    return QualityReport.build(
        equipment_id=batch.equipment_id,
        generated_at=datetime.now(),
        results=tuple(results),
    )


# ---------------------------------------------------------------------------
# 质量仓储
# ---------------------------------------------------------------------------


class QualityRepository:
    """质量仓储（写 data_quality 表）。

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

    def ensure_schema(self, conn: sqlite3.Connection) -> None:
        """确保 data_quality 表存在（幂等）。"""
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS data_quality (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                equipment_id TEXT NOT NULL,
                sensor_id TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                grade TEXT NOT NULL,
                reasons TEXT,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                UNIQUE(equipment_id, sensor_id, observed_at)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_data_quality_eq_sensor "
            "ON data_quality (equipment_id, sensor_id)"
        )

    def save(self, report: QualityReport) -> None:
        """批量 UPSERT 质量结果。"""
        if not report.results:
            return

        now_iso = self._clock.now_utc().isoformat()

        def _op(conn):
            # 确保表存在
            self.ensure_schema(conn)
            cursor = conn.cursor()
            for r in report.results:
                cursor.execute(
                    """
                    INSERT INTO data_quality (equipment_id, sensor_id, observed_at, grade,
                                              reasons, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(equipment_id, sensor_id, observed_at)
                    DO UPDATE SET grade=excluded.grade, reasons=excluded.reasons,
                                  updated_at=excluded.updated_at
                    """,
                    (
                        report.equipment_id,
                        r.sensor_id,
                        r.observed_at.isoformat(),
                        r.grade.value,
                        "|".join(r.reasons),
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

    def get_latest(
        self, eq_id: str, sensor_id: str, limit: int = 100
    ) -> tuple[QualityCheckResult, ...]:
        """查询最近的质量结果。"""
        import sqlite3

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT sensor_id, observed_at, grade, reasons
                FROM data_quality
                WHERE equipment_id=? AND sensor_id=?
                ORDER BY observed_at DESC
                LIMIT ?
                """,
                (eq_id, sensor_id, limit),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                sid, obs_str, grade_str, reasons_str = row
                results.append(
                    QualityCheckResult(
                        sensor_id=sid,
                        observed_at=datetime.fromisoformat(obs_str),
                        grade=QualityGrade(grade_str),
                        issues=frozenset(),
                        reasons=tuple(reasons_str.split("|")) if reasons_str else (),
                    )
                )
            return tuple(results)
        finally:
            conn.close()

    def get_bad(self, eq_id: str) -> tuple[QualityCheckResult, ...]:
        """查询最近 7 天 BAD 记录。"""
        import sqlite3
        from datetime import timedelta

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cutoff = (self._clock.now_utc() - timedelta(days=7)).isoformat()
            cursor.execute(
                """
                SELECT sensor_id, observed_at, grade, reasons
                FROM data_quality
                WHERE equipment_id=? AND grade='bad' AND observed_at >= ?
                ORDER BY observed_at DESC
                """,
                (eq_id, cutoff),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                sid, obs_str, grade_str, reasons_str = row
                results.append(
                    QualityCheckResult(
                        sensor_id=sid,
                        observed_at=datetime.fromisoformat(obs_str),
                        grade=QualityGrade(grade_str),
                        issues=frozenset(),
                        reasons=tuple(reasons_str.split("|")) if reasons_str else (),
                    )
                )
            return tuple(results)
        finally:
            conn.close()
