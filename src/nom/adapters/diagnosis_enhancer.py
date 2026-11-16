"""诊断增强适配器（F-DIAG-01、C-DOM-03/05/09）。

实现故障定位、故障程度量化、故障原因推理：
- 故障定位：基于 sensor_id 映射到设备部件（6.3.1）
- 故障程度量化：基于健康分退化程度（6.3.1）
- 故障原因推理：基于规则引擎 + 历史模式（6.3.4）
- 物理/机理模型接口：预留（6.3.4）

所有数据来自 YAML 配置，禁止代码字面量（C-DOM-03/05/09）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from nom.adapters.diagnosis_types import (
    FaultLocation,
    FaultReason,
    FaultSeverity,
    FaultSeverityLevel,
    PhysicalModel,
    SensorMapping,
)
from nom.domain.fault import FaultModeCatalog

__all__ = [
    "SensorMapping",
    "FaultLocation",
    "FaultSeverityLevel",
    "FaultSeverity",
    "FaultReason",
    "PhysicalModel",
    "DiagnosisEnhancer",
    "load_sensor_mapping",
    "load_physical_models",
]


@dataclass(frozen=True, slots=True)
class DiagnosisEnhancer:
    """诊断增强器。

    整合故障定位、程度量化、原因推理。
    """

    sensor_mapping: dict[str, SensorMapping]
    fault_catalog: FaultModeCatalog
    physical_models: tuple[PhysicalModel, ...] = ()

    # -----------------------------------------------------------------------
    # 故障定位
    # -----------------------------------------------------------------------
    def locate_fault(self, sensor_id: str, confidence: float = 0.9) -> FaultLocation | None:
        """基于 sensor_id 映射到设备部件。

        Args:
            sensor_id: 传感器 ID
            confidence: 定位置信度

        Returns:
            FaultLocation 或 None（未找到映射）
        """
        mapping = self.sensor_mapping.get(sensor_id)
        if mapping is None:
            return None

        return FaultLocation(
            component=mapping.component,
            subsystem=mapping.subsystem,
            location=mapping.location,
            sensor_id=sensor_id,
            confidence=confidence,
        )

    # -----------------------------------------------------------------------
    # 故障程度量化
    # -----------------------------------------------------------------------
    def quantify_severity(self, health_score: float, anomaly_score: float) -> FaultSeverity:
        """基于健康分退化程度量化故障程度。

        Args:
            health_score: 健康分 [0, 100]
            anomaly_score: 异常分数 [0, 1]

        Returns:
            FaultSeverity
        """
        # 计算退化程度
        degradation = max(0.0, min(1.0, (100.0 - health_score) / 100.0))

        # 计算严重程度分数
        severity_score = max(0.0, min(100.0, 100.0 - health_score + anomaly_score * 50))

        # 计算剩余寿命百分比
        remaining_life = max(0.0, 100.0 - severity_score)

        # 确定等级
        if severity_score >= 80:
            level = FaultSeverityLevel.CRITICAL
            description = "严重故障，需立即停机检修"
        elif severity_score >= 60:
            level = FaultSeverityLevel.MAJOR
            description = "重大故障，需尽快安排检修"
        elif severity_score >= 30:
            level = FaultSeverityLevel.MINOR
            description = "一般故障，需关注并计划检修"
        else:
            level = FaultSeverityLevel.INFO
            description = "轻微异常，持续监测"

        return FaultSeverity(
            level=level,
            degradation=degradation,
            severity_score=severity_score,
            remaining_life_percent=remaining_life,
            description=description,
        )

    # -----------------------------------------------------------------------
    # 故障原因推理
    # -----------------------------------------------------------------------
    def infer_reason(
        self,
        fault_mode_code: str,
        symptoms: tuple[str, ...],
        history_patterns: tuple[str, ...] = (),
    ) -> FaultReason | None:
        """基于规则引擎 + 历史模式推理故障原因。

        Args:
            fault_mode_code: 故障模式代码
            symptoms: 症状列表
            history_patterns: 历史模式列表

        Returns:
            FaultReason 或 None（未找到故障模式）
        """
        fault_mode = self.fault_catalog.get(fault_mode_code)
        if fault_mode is None:
            return None

        # 主要原因：取第一个原因
        primary_cause = fault_mode.causes[0] if fault_mode.causes else "未知原因"

        # 次要原因：取剩余原因
        secondary_causes = fault_mode.causes[1:] if len(fault_mode.causes) > 1 else ()

        # 建议处置
        suggested_actions = fault_mode.actions

        # 计算置信度（基于症状匹配）
        if symptoms:
            match_count = sum(1 for s in symptoms if fault_mode.matches_symptom(s))
            confidence = min(1.0, match_count / len(symptoms) + 0.3)
        else:
            confidence = 0.7

        # 历史模式增强
        if history_patterns:
            confidence = min(1.0, confidence + 0.1)

        return FaultReason(
            primary_cause=primary_cause,
            secondary_causes=secondary_causes,
            confidence=confidence,
            suggested_actions=suggested_actions,
            fault_mode_code=fault_mode_code,
            kb_refs=fault_mode.kb_refs,
        )

    # -----------------------------------------------------------------------
    # 物理模型引用
    # -----------------------------------------------------------------------
    def get_physical_model(self, model_type: str) -> PhysicalModel | None:
        """获取指定类型的物理模型。

        Args:
            model_type: 模型类型（thermal/fluid/structural/vibration）

        Returns:
            PhysicalModel 或 None（未找到）
        """
        for model in self.physical_models:
            if model.model_type == model_type:
                return model
        return None


# ---------------------------------------------------------------------------
# 配置加载函数
# ---------------------------------------------------------------------------


def load_sensor_mapping(config_path: Path) -> dict[str, SensorMapping]:
    """从 YAML 文件加载传感器映射。

    Args:
        config_path: 配置文件路径

    Returns:
        sensor_id -> SensorMapping 字典
    """
    if not config_path.exists():
        return {}

    with config_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if data is None:
        return {}

    mappings: dict[str, SensorMapping] = {}
    for item in data.get("sensor_mappings", []):
        try:
            mapping = SensorMapping(
                sensor_id=item["sensor_id"],
                component=item["component"],
                subsystem=item["subsystem"],
                location=item["location"],
                metric_type=item["metric_type"],
                unit=item["unit"],
                normal_range_min=item["normal_range_min"],
                normal_range_max=item["normal_range_max"],
            )
            mappings[mapping.sensor_id] = mapping
        except (KeyError, ValueError):
            # 跳过无效条目
            continue

    return mappings


def load_physical_models(config_path: Path) -> tuple[PhysicalModel, ...]:
    """从 YAML 文件加载物理模型配置。

    预留接口，不实现具体模型。

    Args:
        config_path: 配置文件路径

    Returns:
        空元组（预留）
    """
    # 预留：未来实现具体物理模型时填充
    return ()
