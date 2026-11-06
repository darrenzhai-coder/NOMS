"""领域层：纯逻辑（规则、健康、特征、分类法）。

禁止依赖框架与基础设施（C-ARCH-01）。
"""

from __future__ import annotations

from nom.domain.codes import (
    EquipmentCode,
    EquipmentCodeGenerator,
    EquipmentStatus,
    SensorStatus,
    SiteCode,
    SystemCode,
    SystemKind,
)
from nom.domain.config_schema import (
    AnalysisParams,
    ConfidenceThresholds,
    DiagnosisConfig,
    DomainConfig,
    HealthWeights,
    QualityGateThresholds,
    validate_domain_config,
)
from nom.domain.entities import (
    Component,
    Equipment,
    Sensor,
    Site,
    System,
)
from nom.domain.fault import (
    FaultMode,
    FaultModeCatalog,
    Severity,
)
from nom.domain.scenario import (
    DegradationFunction,
    DegradationKind,
    Metric,
    ScenarioKind,
    ScenarioSpec,
    SensorSpec,
)
from nom.domain.rule import (
    Rule,
    RuleCondition,
    RuleHit,
    RuleSet,
    RuleWhen,
)
from nom.domain.dataset import (
    DataPoint,
    DatasetManifest,
    GeneratedDataset,
    RulLabel,
)
from nom.domain.golden import (
    AssertionKind,
    GoldenAssertion,
    GoldenScenario,
    GoldenSuite,
    RegressionResult,
    SuiteReport,
    evaluate_suite,
    compute_confidence_interval,
    compute_recall_rate,
    compute_false_alarm_rate,
    compute_rul_metrics,
    compute_interval_coverage,
)
from nom.domain.run_to_failure import (
    FailureCriterion,
    RunToFailureSpec,
    RunToFailureResult,
    TrajectoryPoint,
    generate_dataset_from_trajectories,
    generate_trajectory,
)

__all__ = [
    # 配置值对象与校验器
    "AnalysisParams",
    "ConfidenceThresholds",
    "DiagnosisConfig",
    "DomainConfig",
    "HealthWeights",
    "QualityGateThresholds",
    "validate_domain_config",
    # 故障模式
    "FaultMode",
    "FaultModeCatalog",
    "Severity",
    # 仿真场景 & 退化函数
    "DegradationFunction",
    "DegradationKind",
    "Metric",
    "ScenarioKind",
    "ScenarioSpec",
    "SensorSpec",
    # 规则
    "Rule",
    "RuleCondition",
    "RuleHit",
    "RuleSet",
    "RuleWhen",
    # 数据集
    "DataPoint",
    "DatasetManifest",
    "GeneratedDataset",
    "RulLabel",
    # 黄金数据集回归基线
    "AssertionKind",
    "GoldenAssertion",
    "GoldenScenario",
    "GoldenSuite",
    "RegressionResult",
    "SuiteReport",
    "evaluate_suite",
    "compute_confidence_interval",
    "compute_recall_rate",
    "compute_false_alarm_rate",
    "compute_rul_metrics",
    "compute_interval_coverage",
    # 全寿命轨迹
    "FailureCriterion",
    "RunToFailureSpec",
    "RunToFailureResult",
    "TrajectoryPoint",
    "generate_dataset_from_trajectories",
    "generate_trajectory",
    # 实体与编码
    "Component",
    "Equipment",
    "EquipmentCode",
    "EquipmentCodeGenerator",
    "EquipmentStatus",
    "Sensor",
    "SensorStatus",
    "Site",
    "SiteCode",
    "System",
    "SystemCode",
    "SystemKind",
]
