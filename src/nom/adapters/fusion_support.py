"""融合诊断增强支持（F-DIAG-01）。

从 ``fusion`` 拆出，保证单文件 ≤400 行（C-ARCH-03）：
- 传感器映射值对象与加载
- 故障定位 / 程度量化 / 原因推理辅助函数
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from nom.adapters.fusion_types import FaultLocation
from nom.domain.fault import FaultModeCatalog

__all__ = [
    "SensorMapping",
    "load_sensor_mapping",
    "create_enhancer",
    "locate_fault",
    "quantify_severity",
    "infer_reason",
]


@dataclass(frozen=True, slots=True)
class _SeverityResult:
    """严重程度结果（内部使用）。"""

    level: str
    degradation: float
    severity_score: float
    remaining_life_percent: float
    description: str


@dataclass(frozen=True, slots=True)
class _ReasonResult:
    """原因结果（内部使用）。"""

    primary_cause: str
    secondary_causes: tuple[str, ...]
    confidence: float
    suggested_actions: tuple[str, ...]
    fault_mode_code: str
    kb_refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SensorMapping:
    """传感器到设备部件的映射。"""

    sensor_id: str
    component: str
    subsystem: str
    location: str
    metric_type: str
    unit: str
    normal_range_min: float
    normal_range_max: float

    def __post_init__(self) -> None:
        if not self.sensor_id:
            raise ValueError("sensor_id 不能为空")
        if not self.component:
            raise ValueError("component 不能为空")
        if self.normal_range_min > self.normal_range_max:
            raise ValueError(
                f"normal_range_min({self.normal_range_min}) "
                f"> normal_range_max({self.normal_range_max})"
            )


_SENSOR_MAPPING_CACHE: dict[str, SensorMapping] = {}


def locate_fault(sensor_id: str) -> FaultLocation | None:
    """基于 sensor_id 映射到设备部件。

    Args:
        sensor_id: 传感器 ID

    Returns:
        FaultLocation 或 None（未找到映射）
    """
    mapping = _SENSOR_MAPPING_CACHE.get(sensor_id)
    if mapping is None:
        return None

    return FaultLocation(
        component=mapping.component,
        subsystem=mapping.subsystem,
        location=mapping.location,
        sensor_id=sensor_id,
        confidence=0.9,
    )


def quantify_severity(health_score: float | None, anomaly_score: float) -> _SeverityResult:
    """基于健康分退化程度量化故障程度。

    Args:
        health_score: 健康分 [0, 100]
        anomaly_score: 异常分数 [0, 1]

    Returns:
        _SeverityResult
    """
    h = health_score if health_score is not None else 100.0

    degradation = max(0.0, min(1.0, (100.0 - h) / 100.0))
    severity_score = max(0.0, min(100.0, 100.0 - h + anomaly_score * 50))
    remaining_life = max(0.0, 100.0 - severity_score)

    if severity_score >= 80:
        level = "critical"
        description = "严重故障，需立即停机检修"
    elif severity_score >= 60:
        level = "major"
        description = "重大故障，需尽快安排检修"
    elif severity_score >= 30:
        level = "minor"
        description = "一般故障，需关注并计划检修"
    else:
        level = "info"
        description = "轻微异常，持续监测"

    return _SeverityResult(
        level=level,
        degradation=degradation,
        severity_score=severity_score,
        remaining_life_percent=remaining_life,
        description=description,
    )


def infer_reason(
    catalog: FaultModeCatalog,
    fault_mode_code: str,
    symptoms: tuple[str, ...],
) -> _ReasonResult | None:
    """基于规则引擎推理故障原因。

    Args:
        catalog: 故障模式目录
        fault_mode_code: 故障模式代码
        symptoms: 症状列表

    Returns:
        _ReasonResult 或 None（未找到故障模式）
    """
    fault_mode = catalog.get(fault_mode_code)
    if fault_mode is None:
        # 故障模式目录为空或未知故障模式码时，基于传感器 ID 返回默认推理
        # 这确保即使目录未配置，也能给出基本原因建议
        primary_cause = f"传感器 {fault_mode_code} 检测到异常，需进一步诊断"
        secondary_causes: tuple[str, ...] = ()
        suggested_actions = ("检查传感器连接与校准", "查看历史趋势数据", "确认工况变化")
        confidence = 0.5

        if symptoms:
            # 有症状时提高置信度
            confidence = min(1.0, 0.5 + len(symptoms) * 0.1)

        return _ReasonResult(
            primary_cause=primary_cause,
            secondary_causes=secondary_causes,
            confidence=confidence,
            suggested_actions=suggested_actions,
            fault_mode_code=fault_mode_code,
            kb_refs=(),
        )

    primary_cause = fault_mode.causes[0] if fault_mode.causes else "未知原因"
    secondary_causes = fault_mode.causes[1:] if len(fault_mode.causes) > 1 else ()
    suggested_actions = fault_mode.actions

    if symptoms:
        match_count = sum(1 for s in symptoms if fault_mode.matches_symptom(s))
        confidence = min(1.0, match_count / len(symptoms) + 0.3)
    else:
        confidence = 0.7

    return _ReasonResult(
        primary_cause=primary_cause,
        secondary_causes=secondary_causes,
        confidence=confidence,
        suggested_actions=suggested_actions,
        fault_mode_code=fault_mode_code,
        kb_refs=fault_mode.kb_refs,
    )


def load_sensor_mapping(config_path: Path) -> dict[str, SensorMapping]:
    """从 YAML 文件加载传感器映射。

    原地更新模块级缓存，保证已导入缓存引用的调用方可见（无需 rebind）。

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
            continue

    _SENSOR_MAPPING_CACHE.clear()
    _SENSOR_MAPPING_CACHE.update(mappings)
    return dict(_SENSOR_MAPPING_CACHE)


def create_enhancer(config_path: Path | None = None) -> None:
    """创建诊断增强器（初始化传感器映射缓存）。

    Args:
        config_path: 传感器映射配置文件路径，默认使用 config/sensor_mapping.yaml
    """
    if config_path is None:
        config_path = Path("config/sensor_mapping.yaml")

    load_sensor_mapping(config_path)
