"""适配器层：端口的具体实现（DB、仿真、模型、时钟、ID、平台）。

本层只允许被 ``nom.bootstrap`` 装配（C-ARCH-02/05）。其他层不得直接导入
本层具体实现；需要能力时依赖 ``nom.ports`` 中的协议。
"""

from __future__ import annotations

from nom.adapters.data_source_registry import (
    DataSourceRegistry,
    create_data_sources,
)
from nom.adapters.live_file import LiveFileDataSource
from nom.adapters.detection_report import (
    DetectionReport,
    EvaluationReport,
    evaluate_detector,
)
from nom.adapters.feature_computer import (
    FeatureRepository,
    FeatureSet,
    FeatureVector,
    compute_features,
    recompute_features,
)
from nom.adapters.diagnosis_repository import DiagnosisRepository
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
from nom.adapters.rul_predictor import (
    RulEstimate,
    RulRepository,
    RulStatus,
    estimate_rul,
    estimate_rul_from_trajectory,
)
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
from nom.adapters.report_generator import (
    Report,
    ReportContent,
    ReportMeta,
    ReportRepository,
    compute_analysis,
    generate_report,
)
from nom.adapters.quality_gate import (
    QualityCheckResult,
    QualityGrade,
    QualityIssue,
    QualityRepository,
    QualityReport,
    check_quality,
)
from nom.adapters.replay import ReplayDataSource
from nom.adapters.simulated import SimulatedDataSource
from nom.adapters.ensemble_detector import EnsembleDetector
from nom.adapters.statistical_detector import StatisticalDetector
from nom.adapters.write_coordinator import (
    WriteCoordinator,
    create_write_coordinator,
)

__all__ = [
    "check_quality",
    "compute_features",
    "create_data_sources",
    "DataSourceRegistry",
    "DetectionReport",
    "DiagnosisRepository",
    "DiagnosisStatus",
    "EnsembleDetector",
    "EvaluationReport",
    "Evidence",
    "evaluate_detector",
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
    "WriteCoordinator",
    "create_write_coordinator",
    "fuse_detections",
    "recompute_features",
]
