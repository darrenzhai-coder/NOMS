"""适配器层：端口的具体实现（DB、仿真、模型、时钟、ID、平台）。

本层只允许被 ``nom.bootstrap`` 装配（C-ARCH-02/05）。其他层不得直接导入
本层具体实现；需要能力时依赖 ``nom.ports`` 中的协议。
"""

from __future__ import annotations

from nom.adapters.compressor import (
    NoopCompressor,
    SnappyCompressor,
)
from nom.adapters.data_source_registry import (
    DataSourceRegistry,
    create_data_sources,
)
from nom.adapters.deep_learning_detector import DeepLearningDetector
from nom.adapters.detection_report import (
    DetectionReport,
    EvaluationReport,
    evaluate_detector,
)
from nom.adapters.diagnosis_repository import DiagnosisRepository
from nom.adapters.ensemble_detector import EnsembleDetector
from nom.adapters.external import (
    BaseExternalAdapter,
    ExternalSourceConfig,
    ExternalSourceError,
)
from nom.adapters.external.dcs import DcsAdapter
from nom.adapters.external.file_drop import FileDropAdapter
from nom.adapters.external.rest import ThirdPartyAdapter
from nom.adapters.feature_compressor import (
    CompressedFeatures,
    compress_features,
    merge_feature_sets,
    standardize_features,
)
from nom.adapters.feature_computer import (
    FeatureSet,
    FeatureVector,
    compute_features,
    recompute_features,
)
from nom.adapters.feature_computer_freq import (
    CepstrumFeatures,
    EnvelopeFeatures,
    FrequencyDomainFeatures,
    SpectrumFeatures,
    analyze_cepstrum,
    analyze_envelope,
    analyze_spectrum,
    compute_frequency_features,
    compute_spectrum,
    fft_radix2,
    format_frequency_features,
    hilbert_transform,
    next_power_of_two,
)
from nom.adapters.feature_repository import FeatureRepository
from nom.adapters.frequency_detector import FrequencyDetector
from nom.adapters.fusion import (
    DiagnosisStatus,
    Evidence,
    FusionResult,
    RuleHitEvidence,
    fuse_detections,
)
from nom.adapters.health_scorer import (
    HealthLevel,
    HealthRepository,
    HealthScore,
    compute_health_score,
    compute_trend,
)
from nom.adapters.live_file import LiveFileDataSource
from nom.adapters.object_store import (
    ObjectStore,
    create_object_store,
)
from nom.adapters.quality_gate import (
    QualityCheckResult,
    QualityGrade,
    QualityIssue,
    QualityReport,
    QualityRepository,
    check_quality,
)
from nom.adapters.replay import ReplayDataSource
from nom.adapters.report_generator import (
    Report,
    ReportContent,
    ReportMeta,
    ReportRepository,
    compute_analysis,
    generate_report,
)
from nom.adapters.rul_predictor import (
    RulEstimate,
    RulRepository,
    RulStatus,
    estimate_rul,
    estimate_rul_from_trajectory,
)
from nom.adapters.rule_registry import (
    RuleRegistryConfigError,
    YamlRuleRegistry,
)
from nom.adapters.simulated import SimulatedDataSource
from nom.adapters.statistical_detector import StatisticalDetector
from nom.adapters.warning_engine import (
    Warning,
    WarningReport,
    WarningStatus,
    WarningType,
    acknowledge_warning,
    generate_warnings,
    resolve_warning,
)
from nom.adapters.warning_repository import WarningRepository
from nom.adapters.write_coordinator import (
    WriteCoordinator,
    create_write_coordinator,
)

__all__ = [
    "YamlRuleRegistry",
    "RuleRegistryConfigError",
    "BaseExternalAdapter",
    "check_quality",
    "compute_features",
    "create_data_sources",
    "DataSourceRegistry",
    "DcsAdapter",
    "DetectionReport",
    "DiagnosisRepository",
    "DiagnosisStatus",
    "EnsembleDetector",
    "EvaluationReport",
    "Evidence",
    "evaluate_detector",
    "ExternalSourceConfig",
    "ExternalSourceError",
    "FileDropAdapter",
    "HealthLevel",
    "HealthRepository",
    "HealthScore",
    "compute_health_score",
    "compute_trend",
    "FeatureRepository",
    "RulEstimate",
    "RulRepository",
    "RulStatus",
    "estimate_rul",
    "estimate_rul_from_trajectory",
    "FeatureSet",
    "ThirdPartyAdapter",
    "Warning",
    "WarningReport",
    "WarningRepository",
    "WarningStatus",
    "WarningType",
    "acknowledge_warning",
    "generate_warnings",
    "resolve_warning",
    "FeatureVector",
    "Report",
    "ReportContent",
    "ReportMeta",
    "ReportRepository",
    "compute_analysis",
    "generate_report",
    "FusionResult",
    "LiveFileDataSource",
    "QualityCheckResult",
    "QualityGrade",
    "QualityIssue",
    "QualityRepository",
    "QualityReport",
    "ReplayDataSource",
    "RuleHitEvidence",
    "SimulatedDataSource",
    "StatisticalDetector",
    "FrequencyDetector",
    "DeepLearningDetector",
    "WriteCoordinator",
    "create_write_coordinator",
    # 压缩与对象存储（F-DATA-07）
    "SnappyCompressor",
    "NoopCompressor",
    "ObjectStore",
    "create_object_store",
    "fuse_detections",
    "recompute_features",
    # 频域特征（F-FEAT-01）
    "CepstrumFeatures",
    "EnvelopeFeatures",
    "FrequencyDomainFeatures",
    "SpectrumFeatures",
    "analyze_cepstrum",
    "analyze_envelope",
    "analyze_spectrum",
    "compute_frequency_features",
    "compute_spectrum",
    "format_frequency_features",
    "hilbert_transform",
    # 数据压缩与重组（F-FEAT-01）
    "CompressedFeatures",
    "compress_features",
    "standardize_features",
    "merge_feature_sets",
]
