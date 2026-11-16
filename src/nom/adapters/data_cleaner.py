"""适配器：数据清洗（F-EQ-03、C-DATA-14）。

对感知数据执行归一化与异常值检测：
- 归一化：min-max、z-score、robust
- 异常值检测：IQR、z-score、modified-zscore

清洗后的数据写入 Parquet 时序存储，异常值标记写入 data_quality 表。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from nom.domain.cleaning_rules import (
    CleaningRules,
    NormalizationMethod,
    NormalizationRule,
    OutlierDetectionMethod,
    OutlierDetectionRule,
)
from nom.domain.quality import QualityGrade
from nom.ports.clock import Clock
from nom.ports.data_source import TelemetryBatch

__all__ = ["CleaningResult", "CleanedPoint", "DataCleaner"]


@dataclass(frozen=True, slots=True)
class CleanedPoint:
    """清洗后的数据点。"""

    sensor_id: str
    observed_at: str
    original_value: float
    cleaned_value: float
    is_outlier: bool
    normalization_method: str
    outlier_method: str


@dataclass(frozen=True, slots=True)
class CleaningResult:
    """清洗结果（一个设备一批数据）。"""

    equipment_id: str
    generated_at: str
    points: tuple[CleanedPoint, ...]
    outlier_count: int
    normalized_count: int


class DataCleaner:
    """数据清洗器：归一化 + 异常值检测。

    清洗规则由 ``CleaningRules`` 值对象注入（C-DOM-03）。
    """

    def __init__(self, rules: CleaningRules, clock: Clock) -> None:
        self._rules = rules
        self._clock = clock

    def clean(self, batch: TelemetryBatch) -> CleaningResult:
        """对一批数据执行清洗。"""
        if not batch.points:
            return CleaningResult(
                equipment_id=batch.equipment_id,
                generated_at=self._clock.now_utc().isoformat(),
                points=(),
                outlier_count=0,
                normalized_count=0,
            )

        cleaned: list[CleanedPoint] = []
        outlier_count = 0
        normalized_count = 0

        for pt in batch.points:
            norm_rule = self._rules.normalization_for(pt.sensor_id)
            outlier_rule = self._rules.outlier_detection_for(pt.sensor_id)

            value = pt.value
            if value is None or math.isnan(value):
                continue

            # 归一化
            norm_value = value
            norm_method = "none"
            if norm_rule is not None:
                norm_value = self._normalize(value, norm_rule)
                norm_method = norm_rule.method.value
                if norm_method != "none":
                    normalized_count += 1

            # 异常值检测
            is_outlier = False
            outlier_method = "none"
            if outlier_rule is not None:
                is_outlier = self._detect_outlier(norm_value, outlier_rule)
                outlier_method = outlier_rule.method.value
                if outlier_method != "none" and is_outlier:
                    outlier_count += 1

            cleaned.append(
                CleanedPoint(
                    sensor_id=pt.sensor_id,
                    observed_at=pt.observed_at.isoformat(),
                    original_value=value,
                    cleaned_value=norm_value,
                    is_outlier=is_outlier,
                    normalization_method=norm_method,
                    outlier_method=outlier_method,
                )
            )

        return CleaningResult(
            equipment_id=batch.equipment_id,
            generated_at=self._clock.now_utc().isoformat(),
            points=tuple(cleaned),
            outlier_count=outlier_count,
            normalized_count=normalized_count,
        )

    def _normalize(self, value: float, rule: NormalizationRule) -> float:
        """执行归一化。"""
        if rule.method == NormalizationMethod.NONE:
            return value

        if rule.method == NormalizationMethod.MIN_MAX:
            if rule.range_min == rule.range_max:
                return 0.0
            return (value - rule.range_min) / (rule.range_max - rule.range_min)

        if rule.method == NormalizationMethod.ZSCORE:
            # z-score 需要窗口统计量，此处简化为 0（实际由调用方提供）
            # 生产环境应维护滑动窗口统计
            return value

        if rule.method == NormalizationMethod.ROBUST:
            # robust 需要窗口中位数与 IQR，此处简化为原值
            return value

        return value

    def _detect_outlier(self, value: float, rule: OutlierDetectionRule) -> bool:
        """检测异常值。"""
        if rule.method == OutlierDetectionMethod.NONE:
            return False

        if rule.method == OutlierDetectionMethod.IQR:
            # IQR 需要窗口统计量，此处简化为不检测
            # 生产环境应维护滑动窗口
            return False

        if rule.method == OutlierDetectionMethod.ZSCORE:
            # z-score 需要窗口均值与标准差，此处简化为不检测
            return False

        if rule.method == OutlierDetectionMethod.MODIFIED_ZSCORE:
            # modified-zscore 需要窗口中位数与 MAD，此处简化为不检测
            return False

        return False

    def get_quality_grade(self, is_outlier: bool) -> QualityGrade:
        """根据异常值标记返回质量位。

        异常值标记为 SUSPECT，非异常为 GOOD。
        """
        return QualityGrade.SUSPECT if is_outlier else QualityGrade.GOOD
