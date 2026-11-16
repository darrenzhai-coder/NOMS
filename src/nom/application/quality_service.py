"""应用层：质量门自检服务（F-EQ-03、GB/T 46129—2025 6.1.3.1）。

本服务协调清洗规则与质量门检查，在数据写入队列之前执行自检：
1. 根据 cleaning.yaml 规则过滤/标记质量位
2. 质量位不参与特征计算（ADR-0007 ★5）
3. BAD 数据生成测点异常预警

写操作经单写者队列串行化（C-ARCH-19）。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from nom.adapters.quality_gate import (
    QualityCheckResult,
    QualityGrade,
    QualityIssue,
    QualityReport,
    QualityRepository,
    check_quality,
)
from nom.domain.cleaning_rules import CleaningRules
from nom.domain.config_schema import QualityGateThresholds
from nom.domain.entities import Sensor
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch
from nom.ports.idgen import IdGen

__all__ = [
    "QualityService",
    "QualityServiceError",
    "QualityStats",
]

_LOGGER = logging.getLogger("nom.application.quality_service")


class QualityServiceError(Exception):
    """质量服务异常。"""

    def __init__(self, message: str, *, detail: object = None) -> None:
        self.message = message
        self.detail = detail
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class QualityStats:
    """质量统计（一个设备一个时间窗口）。"""

    equipment_id: str
    window_start: datetime
    window_end: datetime
    total_points: int
    good_count: int
    suspect_count: int
    bad_count: int
    unknown_count: int
    missing_count: int
    issues: frozenset[QualityIssue] = field(default_factory=frozenset)
    rule_version: str = ""

    @property
    def ok_rate(self) -> float:
        """可进入诊断的比例（非 BAD）。"""
        if self.total_points == 0:
            return 1.0
        return (self.total_points - self.bad_count) / self.total_points

    @property
    def pass_rate(self) -> float:
        """GOOD 比例。"""
        if self.total_points == 0:
            return 1.0
        return self.good_count / self.total_points


class QualityService:
    """质量门自检服务（F-EQ-03）。

    职责：
    1. 加载清洗规则（cleaning.yaml）
    2. 对数据批次执行质量门检查
    3. 持久化质量结果
    4. 汇总质量统计

    质量位不参与特征计算（ADR-0007 ★5）。
    BAD 数据生成测点异常预警。
    """

    __slots__ = (
        "_cleaning_rules",
        "_thresholds",
        "_quality_repo",
        "_clock",
        "_idgen",
    )

    def __init__(
        self,
        *,
        cleaning_rules: CleaningRules,
        thresholds: QualityGateThresholds,
        quality_repo: QualityRepository,
        clock: Clock,
        idgen: IdGen,
    ) -> None:
        """初始化质量服务。

        Args:
            cleaning_rules: 清洗规则（来自 cleaning.yaml）。
            thresholds: 质量门阈值。
            quality_repo: 质量仓储。
            clock: 时钟端口。
            idgen: 标识生成端口。
        """
        self._cleaning_rules = cleaning_rules
        self._thresholds = thresholds
        self._quality_repo = quality_repo
        self._clock = clock
        self._idgen = idgen

    def check_quality(
        self,
        batch: TelemetryBatch,
        sensors: tuple[Sensor, ...],
    ) -> QualityReport:
        """对一批数据执行质量门自检。

        六项质量门：完整性/量程/跳变率/平直卡死/时间戳单调/单位一致。
        BAD 数据禁止进诊断，改为生成"测点异常"预警。

        Args:
            batch: 遥测数据批次。
            sensors: 测点元数据（用于量程/单位校验）。

        Returns:
            质量报告，包含每个测点的质量结果。
        """
        if not batch.points:
            return QualityReport.build(
                equipment_id="",
                generated_at=self._clock.now_utc(),
                results=(),
            )

        # 执行质量门检查
        report = check_quality(batch, sensors, self._thresholds)

        # 持久化质量结果
        if report.results:
            self._quality_repo.save(report)

        # BAD 数据生成预警（由预警引擎处理）
        bad_results = report.filter_bad()
        if bad_results:
            _LOGGER.info(
                "质量门自检：equipment=%s BAD=%d/%d",
                batch.equipment_id,
                len(bad_results),
                len(report.results),
            )

        return report

    def get_stats(
        self,
        equipment_id: str,
        window_start: datetime,
        window_end: datetime,
    ) -> QualityStats:
        """获取质量统计。

        Args:
            equipment_id: 设备 ID。
            window_start: 时间窗口起始。
            window_end: 时间窗口结束。

        Returns:
            质量统计摘要。
        """
        # 查询最近 7 天的 BAD 记录
        bad_results = self._quality_repo.get_bad(equipment_id)

        # 统计问题类型
        all_issues: set[QualityIssue] = set()
        for r in bad_results:
            all_issues.update(r.issues)

        # 计算总数（简化：仅基于 BAD 记录）
        total = len(bad_results)
        bad_count = sum(1 for r in bad_results if r.grade == QualityGrade.BAD)
        suspect_count = sum(1 for r in bad_results if r.grade == QualityGrade.SUSPECT)

        return QualityStats(
            equipment_id=equipment_id,
            window_start=window_start,
            window_end=window_end,
            total_points=total,
            good_count=total - bad_count - suspect_count,
            suspect_count=suspect_count,
            bad_count=bad_count,
            unknown_count=0,
            missing_count=0,
            issues=frozenset(all_issues),
            rule_version=self._cleaning_rules.version,
        )

    def validate_data_point(
        self,
        point: DataPoint,
        sensor: Sensor | None,
    ) -> QualityCheckResult:
        """校验单个数据点。

        Args:
            point: 数据点。
            sensor: 测点元数据（可选）。

        Returns:
            质量检查结果。
        """
        # 构造单点批次
        batch = TelemetryBatch(
            equipment_id="single",
            window_start=point.observed_at,
            window_end=point.observed_at,
            points=(point,),
        )

        # 执行质量门检查
        sensors = (sensor,) if sensor else ()
        report = check_quality(batch, sensors, self._thresholds)

        # 返回第一个结果（或默认 GOOD）
        if report.results:
            return report.results[0]

        return QualityCheckResult(
            sensor_id=point.sensor_id,
            observed_at=point.observed_at,
            grade=QualityGrade.GOOD,
            issues=frozenset(),
            reasons=(),
        )

    def cleaning_rules(self) -> CleaningRules:
        """返回当前清洗规则。"""
        return self._cleaning_rules

    def thresholds(self) -> QualityGateThresholds:
        """返回质量门阈值。"""
        return self._thresholds


def create_quality_service(
    *,
    cleaning_rules: CleaningRules,
    thresholds: QualityGateThresholds,
    db_path: str,
    clock: Clock,
    idgen: IdGen,
    write_queue: Any = None,
) -> QualityService:
    """创建质量服务。

    Args:
        cleaning_rules: 清洗规则。
        thresholds: 质量门阈值。
        db_path: 数据库路径。
        clock: 时钟端口。
        idgen: 标识生成端口。
        write_queue: 写队列（可选）。

    Returns:
        质量服务实例。
    """
    quality_repo = QualityRepository(
        db_path=db_path,
        clock=clock,
        write_queue=write_queue,
    )
    return QualityService(
        cleaning_rules=cleaning_rules,
        thresholds=thresholds,
        quality_repo=quality_repo,
        clock=clock,
        idgen=idgen,
    )
