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
from nom.domain.dataset import (
    DataPoint,
    DatasetManifest,
    GeneratedDataset,
    RulLabel,
)
from nom.domain.entities import (
    Component,
    Equipment,
    ObjectRef,
    Sensor,
    Site,
    System,
)
from nom.domain.fault import (
    FaultMode,
    FaultModeCatalog,
    Severity,
)
from nom.domain.fault_localization import (
    EvidenceItem,
    FaultCause,
    FaultLocalizationResult,
    FaultQuantification,
    LocalizationQuery,
)
from nom.domain.golden import (
    AssertionKind,
    GoldenAssertion,
    GoldenScenario,
    GoldenSuite,
    RegressionResult,
    SuiteReport,
    compute_confidence_interval,
    compute_false_alarm_rate,
    compute_interval_coverage,
    compute_recall_rate,
    compute_rul_metrics,
    evaluate_suite,
)
from nom.domain.normalization import (
    NormalizationConfig,
    NormalizationError,
    NormalizationMethod,
    normalize,
)
from nom.domain.operations import (
    InspectionContent,
    InspectionRecord,
    InspectionType,
    Lifecycle,
    LubricationContent,
    LubricationRecord,
    LubricationType,
    MaintenanceContent,
    MaintenanceRecord,
    MaintenanceType,
    OperationsRecord,
    OperationsSource,
    OperationsStatus,
    SparePart,
    SparePartContent,
    SparePartStatus,
)
from nom.domain.rtm import (
    EvidenceItem,
    EvidencePackage,
    RtmReport,
    RtmStatus,
    TraceabilityEntry,
)
from nom.domain.rul import (
    RulEffectivenessResult,
    RulEstimate,
    RulMethod,
    evaluate_rul_effectiveness,
)
from nom.domain.rule import (
    Rule,
    RuleCondition,
    RuleHit,
    RuleSet,
    RuleWhen,
)
from nom.domain.rule_registry import (
    RuleEntry,
    RuleRegistry,
    RuleType,
    RuleTypeError,
)
from nom.domain.run_to_failure import (
    FailureCriterion,
    RunToFailureResult,
    RunToFailureSpec,
    TrajectoryPoint,
    generate_dataset_from_trajectories,
    generate_trajectory,
)
from nom.domain.scenario import (
    DegradationFunction,
    DegradationKind,
    Metric,
    ScenarioKind,
    ScenarioSpec,
    SensorSpec,
)
from nom.domain.spectral import (
    EnvelopeConfig,
    EnvelopeFeature,
    FeatureError,
    SpectralConfig,
    SpectralFeature,
    TimeDomainFeature,
    envelope_analysis,
    spectral_analysis,
    time_domain_features,
)
from nom.domain.warning import (
    WarningRecord,
    WarningStatus,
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
    # 故障定位与原因推理（F-DIAG-01、F-DET-01）
    "EvidenceItem",
    "FaultCause",
    "FaultLocalizationResult",
    "FaultQuantification",
    "LocalizationQuery",
    # RTM 与验收证据包（F-SYS-12、GB/T 46129—2025 9.1.1）
    "EvidencePackage",
    "RtmReport",
    "RtmStatus",
    "TraceabilityEntry",
    # 仿真场景 & 退化函数
    "DegradationFunction",
    "DegradationKind",
    "Metric",
    "ScenarioKind",
    "ScenarioSpec",
    "SensorSpec",
    # 归一化（F-FEAT-01）
    "NormalizationMethod",
    "NormalizationConfig",
    "NormalizationError",
    "normalize",
    # 频域/包络/时域特征（F-FEAT-01）
    "SpectralConfig",
    "SpectralFeature",
    "EnvelopeConfig",
    "EnvelopeFeature",
    "TimeDomainFeature",
    "FeatureError",
    "spectral_analysis",
    "envelope_analysis",
    "time_domain_features",
    # 规则
    "Rule",
    "RuleCondition",
    "RuleHit",
    "RuleSet",
    "RuleWhen",
    # 规则注册表（F-SYS-01）
    "RuleEntry",
    "RuleRegistry",
    "RuleTypeError",
    "RuleType",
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
    # 存储值对象
    "ObjectRef",
    # 运维数据与生命周期（F-DATA-06）
    "Lifecycle",
    "MaintenanceRecord",
    "MaintenanceType",
    "MaintenanceContent",
    "InspectionRecord",
    "InspectionType",
    "InspectionContent",
    "SparePart",
    "SparePartStatus",
    "SparePartContent",
    "LubricationRecord",
    "LubricationType",
    "LubricationContent",
    "OperationsStatus",
    "OperationsSource",
    "OperationsRecord",
    # 预警记录（F-WARN-02）
    "WarningRecord",
    "WarningStatus",
    # RUL 剩余寿命预测（F-RUL-01）
    "RulEstimate",
    "RulMethod",
    "RulEffectivenessResult",
    "evaluate_rul_effectiveness",
]
