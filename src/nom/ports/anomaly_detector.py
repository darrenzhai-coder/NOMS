"""异常检测端口（C-ARCH-04）。

所有检测算法（统计基线、无监督、监督）必须经本端口注入，
业务代码不得直接 import sklearn / scipy。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

__all__ = [
    "AnomalyDetector",
    "AnomalyResult",
    "AnomalyScore",
    "DetectionError",
    "DetectorKind",
]


class DetectorKind(str):
    """检测器类型标识。"""

    STATISTICAL = "statistical"
    ISOLATION_FOREST = "isolation_forest"
    ENSEMBLE = "ensemble"


@dataclass(frozen=True, slots=True)
class AnomalyScore:
    """单测点的异常分数。"""

    sensor_id: str
    value: float  # [0, 1]，1 = 异常
    is_anomalous: bool
    threshold: float


@dataclass(frozen=True, slots=True)
class AnomalyResult:
    """一次检测的结果。"""

    equipment_id: str
    observed_at: datetime
    detector_kind: str
    detector_version: str
    scores: tuple[AnomalyScore, ...]
    anomaly_count: int
    total_count: int

    @property
    def anomaly_rate(self) -> float:
        """异常率。"""
        if self.total_count == 0:
            return 0.0
        return self.anomaly_count / self.total_count


class DetectionError(Exception):
    """检测异常。"""

    def __init__(self, detector: str, message: str, *, detail: object = None) -> None:
        self.detector = detector
        self.message = message
        self.detail = detail
        super().__init__(f"[{detector}] {message}")


@runtime_checkable
class AnomalyDetector(Protocol):
    """异常检测器端口。

    实现方负责具体检测算法（统计基线、IsolationForest、GBDT/RF 等）。
    """

    @property
    def kind(self) -> str:
        """返回检测器类型标识。"""
        ...

    @property
    def version(self) -> str:
        """返回检测器版本（模型版本 + 特征版本）。"""
        ...

    @property
    def is_trained(self) -> bool:
        """检测器是否已训练。"""
        ...

    def fit(self, features: tuple[dict[str, float], ...]) -> None:
        """训练检测器（离线训练）。

        参数:
            features: 特征向量元组（每个元素是一个 dict[str, float]）

        异常:
            DetectionError: 训练失败
        """
        ...

    def predict(self, features: tuple[dict[str, float], ...]) -> tuple[AnomalyScore, ...]:
        """预测异常分数。

        参数:
            features: 特征向量元组

        返回:
            每个特征向量的异常分数

        异常:
            DetectionError: 检测器未训练或预测失败
        """
        ...

    def evaluate(self, features: tuple[dict[str, float], ...], labels: tuple[bool, ...]) -> dict[str, float]:
        """评估检测器性能。

        参数:
            features: 特征向量元组
            labels: 标签元组（True = 异常）

        返回:
            dict: {"precision": float, "recall": float, "f1": float, "auc_roc": float}

        异常:
            DetectionError: 评估失败
        """
        ...

    def close(self) -> None:
        """释放资源（模型句柄等）。"""
        ...