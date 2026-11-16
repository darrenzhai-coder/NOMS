"""端口层：跨层依赖的抽象契约。

只放协议与值对象，不放实现，不产生导入副作用。
"""

from __future__ import annotations

from nom.ports.anomaly_detector import (
    AnomalyDetector,
    AnomalyResult,
    AnomalyScore,
    DetectionError,
    DetectorKind,
)
from nom.ports.compressor import Compressor
from nom.ports.data_source import (
    DataPoint,
    DataSource,
    DataSourceError,
    DataSourceKind,
    TelemetryBatch,
)
from nom.ports.operations_repository import OperationsRepository
from nom.ports.platform import Platform
from nom.ports.warning_repository import WarningRepository

__all__ = [
    # 平台能力
    "Platform",
    # 数据源
    "DataSource",
    "DataSourceKind",
    "DataPoint",
    "TelemetryBatch",
    "DataSourceError",
    # 异常检测
    "AnomalyDetector",
    "DetectorKind",
    "AnomalyScore",
    "AnomalyResult",
    "DetectionError",
    # 压缩（F-DATA-07）
    "Compressor",
    # 运维数据仓储（F-DATA-06）
    "OperationsRepository",
    # 预警仓储（F-WARN-02）
    "WarningRepository",
]
