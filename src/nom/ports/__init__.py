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
from nom.ports.data_source import (
    DataPoint,
    DataSource,
    DataSourceError,
    DataSourceKind,
    TelemetryBatch,
)
from nom.ports.platform import Platform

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
]
