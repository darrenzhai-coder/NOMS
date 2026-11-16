"""容量估算模型（F-SYS-13 部分、ADR-0018、GB/T 46129 7.4.2.7/9.1.4）。

纯计算：输入规模参数，输出存储/内存/CPU 估算与实测偏差判定。
所有系数均可由调用方覆盖，默认值按 D8 与临时保留期给出，并在
``docs/capacity-model.md`` 记录公式与假定。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = [
    "CapacityEstimate",
    "CapacityInputs",
    "DeviationResult",
    "compare_measured",
    "estimate",
]

_SECONDS_PER_DAY = 86_400.0
_BYTES_PER_GB = 1024.0**3
_BYTES_PER_MB = 1024.0**2


@dataclass(frozen=True, slots=True)
class CapacityInputs:
    """容量估算输入（默认值对应 D8）。"""

    equipment_count: int = 2000
    sensor_count: int = 20000
    retention_days: int = 540
    concurrent_users: int = 30
    sample_interval_seconds: float = 10.0
    bytes_per_sample: float = 12.0
    storage_overhead_factor: float = 1.3
    memory_mb_per_user: float = 64.0
    memory_mb_per_10k_sensors: float = 256.0
    memory_base_mb: float = 512.0
    cpu_cores_min: int = 2
    ingest_points_per_core_per_sec: float = 50_000.0

    def __post_init__(self) -> None:
        positive = {
            "equipment_count": self.equipment_count,
            "sensor_count": self.sensor_count,
            "retention_days": self.retention_days,
            "concurrent_users": self.concurrent_users,
            "sample_interval_seconds": self.sample_interval_seconds,
            "bytes_per_sample": self.bytes_per_sample,
            "storage_overhead_factor": self.storage_overhead_factor,
            "cpu_cores_min": self.cpu_cores_min,
            "ingest_points_per_core_per_sec": self.ingest_points_per_core_per_sec,
        }
        for name, value in positive.items():
            if value <= 0:
                raise ValueError(f"{name} 必须 > 0，当前值: {value}")

        non_negative = {
            "memory_mb_per_user": self.memory_mb_per_user,
            "memory_mb_per_10k_sensors": self.memory_mb_per_10k_sensors,
            "memory_base_mb": self.memory_base_mb,
        }
        for name, value in non_negative.items():
            if value < 0:
                raise ValueError(f"{name} 不能为负，当前值: {value}")


@dataclass(frozen=True, slots=True)
class CapacityEstimate:
    """容量估算结果。"""

    model_version: str
    inputs: CapacityInputs
    ingest_points_per_sec: float
    raw_samples_per_day: float
    storage_gb: float
    memory_gb: float
    cpu_cores: int

    def to_dict(self) -> dict[str, object]:
        """序列化为 JSON 友好结构。"""
        return {
            "model_version": self.model_version,
            "inputs": {
                "equipment_count": self.inputs.equipment_count,
                "sensor_count": self.inputs.sensor_count,
                "retention_days": self.inputs.retention_days,
                "concurrent_users": self.inputs.concurrent_users,
                "sample_interval_seconds": self.inputs.sample_interval_seconds,
                "bytes_per_sample": self.inputs.bytes_per_sample,
                "storage_overhead_factor": self.inputs.storage_overhead_factor,
            },
            "ingest_points_per_sec": round(self.ingest_points_per_sec, 3),
            "raw_samples_per_day": round(self.raw_samples_per_day, 1),
            "estimate": {
                "storage_gb": round(self.storage_gb, 3),
                "memory_gb": round(self.memory_gb, 3),
                "cpu_cores": self.cpu_cores,
            },
        }


@dataclass(frozen=True, slots=True)
class DeviationResult:
    """估算与实测的偏差判定。"""

    estimated: float
    measured: float
    tolerance: float
    deviation: float
    within_tolerance: bool
    pending: bool = False

    def to_dict(self) -> dict[str, object]:
        """序列化为 JSON 友好结构。"""
        return {
            "estimated": round(self.estimated, 3),
            "measured": round(self.measured, 3),
            "deviation": round(self.deviation, 4),
            "tolerance": self.tolerance,
            "within_tolerance": self.within_tolerance,
            "pending": self.pending,
        }


def estimate(inputs: CapacityInputs) -> CapacityEstimate:
    """计算容量估算。

    公式：

    - 采样率 = 测点数 / 采样周期（点/秒）
    - 每日样本数 = 采样率 × 86400
    - 原始存储 = 每日样本数 × 保留天数 × 单样本字节 × 冗余系数
    - 内存 = 基础值 + 用户内存 + 按测点规模线性增长的内存
    - CPU 核数 = max(下限, ceil(采样率 / 单核吞吐))
    """
    points_per_sec = inputs.sensor_count / inputs.sample_interval_seconds
    samples_per_day = points_per_sec * _SECONDS_PER_DAY
    storage_bytes = (
        samples_per_day
        * inputs.retention_days
        * inputs.bytes_per_sample
        * inputs.storage_overhead_factor
    )
    memory_mb = (
        inputs.memory_base_mb
        + inputs.concurrent_users * inputs.memory_mb_per_user
        + (inputs.sensor_count / 10_000.0) * inputs.memory_mb_per_10k_sensors
    )
    cpu_cores = max(
        inputs.cpu_cores_min,
        math.ceil(points_per_sec / inputs.ingest_points_per_core_per_sec),
    )
    return CapacityEstimate(
        model_version="capacity-1.0.0",
        inputs=inputs,
        ingest_points_per_sec=points_per_sec,
        raw_samples_per_day=samples_per_day,
        storage_gb=storage_bytes / _BYTES_PER_GB,
        memory_gb=memory_mb / 1024.0,
        cpu_cores=cpu_cores,
    )


def compare_measured(
    estimated: float,
    measured: float | None,
    *,
    tolerance: float = 0.20,
) -> DeviationResult:
    """比较估算与实测；实测缺失时返回 ``pending`` 且不判失败。"""
    if tolerance <= 0:
        raise ValueError(f"tolerance 必须 > 0，当前值: {tolerance}")
    if measured is None or measured <= 0:
        return DeviationResult(
            estimated=estimated,
            measured=0.0,
            tolerance=tolerance,
            deviation=0.0,
            within_tolerance=True,
            pending=True,
        )
    deviation = abs(estimated - measured) / measured
    return DeviationResult(
        estimated=estimated,
        measured=measured,
        tolerance=tolerance,
        deviation=deviation,
        within_tolerance=deviation < tolerance,
    )


def bytes_to_gb(value: int | float) -> float:
    """字节转 GiB（与模型口径一致，1 GiB = 1024^3）。"""
    return float(value) / _BYTES_PER_GB


def bytes_to_mb(value: int | float) -> float:
    """字节转 MiB。"""
    return float(value) / _BYTES_PER_MB
