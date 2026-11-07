"""领域层：数据集生成器值对象与标签真值（C-TEST-05、C-AI-03、M1-06）。

本模块定义数据点、RUL 标签、数据集清单与生成数据集值对象。
**标签必须来自退化函数真值**，禁止随机生成 RUL 标签凑训练集（C-AI-03）。
本模块只产内存结构（tuple[DataPoint, ...]），序列化由 application 层处理。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from nom.domain.scenario import Metric

__all__ = [
    "QUALITY_VALUES",
    "DataPoint",
    "RulLabel",
    "DatasetManifest",
    "GeneratedDataset",
]


# ADR-0007 ★1/★9 裁定：质量位统一为五值（新增 unknown，不等于 good）。
QUALITY_VALUES: frozenset[str] = frozenset(
    {"good", "suspect", "bad", "missing", "unknown"}
)


# ---------------------------------------------------------------------------
# 数据点值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class DataPoint:
    """单条遥测数据点（不可变）。

    校验：t_seconds >= 0；is_anomalous=True 时 fault_mode_code 非空；
    quality 必须属于 ``QUALITY_VALUES``。``quality`` 放在末尾以兼容旧构造点。
    """

    equipment_id: str
    sensor_id: str
    metric: Metric
    t_seconds: float
    value: float
    is_anomalous: bool
    fault_mode_code: str | None = None
    degradation: float | None = None
    quality: str = "unknown"

    def __post_init__(self) -> None:
        if self.t_seconds < 0:
            raise ValueError("t_seconds 必须 >= 0")
        if self.is_anomalous and not self.fault_mode_code:
            raise ValueError("异常数据点必须指定 fault_mode_code")
        if self.degradation is not None and not (0.0 <= self.degradation <= 1.0):
            raise ValueError("degradation 必须在 [0, 1] 范围内")
        if self.quality not in QUALITY_VALUES:
            raise ValueError(
                f"非法 quality: {self.quality!r}，允许值：{sorted(QUALITY_VALUES)}"
            )


# ---------------------------------------------------------------------------
# RUL 标签值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class RulLabel:
    """RUL 标签（不可变，来自退化函数真值，C-AI-03）。

    标签由 ``from_degradation`` 从退化度推导，禁止随机生成。
    """

    equipment_id: str
    t_seconds: float
    rul_hours: float
    rul_lower_hours: float | None = None
    rul_upper_hours: float | None = None
    fault_mode_code: str = ""
    is_terminal: bool = False

    def __post_init__(self) -> None:
        if self.t_seconds < 0:
            raise ValueError("t_seconds 必须 >= 0")
        if self.rul_hours < 0:
            raise ValueError("rul_hours 必须 >= 0")
        if self.rul_lower_hours is not None and self.rul_lower_hours < 0:
            raise ValueError("rul_lower_hours 必须 >= 0")
        if self.rul_upper_hours is not None and self.rul_upper_hours < 0:
            raise ValueError("rul_upper_hours 必须 >= 0")

    @classmethod
    def from_degradation(
        cls,
        eq_id: str,
        t: float,
        degradation: float | None,
        design_life_hours: int,
        fault_code: str,
        step_threshold: float = 0.95,
    ) -> RulLabel:
        """从退化度推导 RUL 标签。

        - rul = design_life * (1 - degradation)
        - degradation >= step_threshold 时 is_terminal=True, rul=0
        - degradation 为 None 或 NaN 时 rul=0, is_terminal=False（数据不足）
        """
        if design_life_hours <= 0:
            raise ValueError("design_life_hours 必须 > 0")
        if degradation is None or math.isnan(degradation):
            return cls(
                equipment_id=eq_id,
                t_seconds=t,
                rul_hours=0.0,
                fault_mode_code=fault_code,
                is_terminal=False,
            )
        deg = max(0.0, min(1.0, degradation))
        if deg >= step_threshold:
            return cls(
                equipment_id=eq_id,
                t_seconds=t,
                rul_hours=0.0,
                fault_mode_code=fault_code,
                is_terminal=True,
            )
        rul = design_life_hours * (1.0 - deg)
        return cls(
            equipment_id=eq_id,
            t_seconds=t,
            rul_hours=rul,
            fault_mode_code=fault_code,
            is_terminal=False,
        )


# ---------------------------------------------------------------------------
# 数据集清单值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class DatasetManifest:
    """数据集清单（不可变，含固定种子与 sha256，C-TEST-05）。"""

    version: str
    generated_at: datetime
    seed: int
    scenario_ids: tuple[str, ...]
    equipment_ids: tuple[str, ...]
    total_points: int
    fault_modes: tuple[str, ...]
    sha256: str

    def __post_init__(self) -> None:
        if len(self.sha256) != 64 or not all(
            c in "0123456789abcdef" for c in self.sha256
        ):
            raise ValueError("sha256 必须为 64 位十六进制")
        if self.total_points < 0:
            raise ValueError("total_points 必须 >= 0")

    def to_dict(self) -> dict[str, object]:
        """可序列化为 JSON 的字典。"""
        return {
            "version": self.version,
            "generated_at": self.generated_at.isoformat(),
            "seed": self.seed,
            "scenario_ids": list(self.scenario_ids),
            "equipment_ids": list(self.equipment_ids),
            "total_points": self.total_points,
            "fault_modes": list(self.fault_modes),
            "sha256": self.sha256,
        }


# ---------------------------------------------------------------------------
# 生成数据集值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class GeneratedDataset:
    """生成数据集（不可变）。"""

    manifest: DatasetManifest
    points: tuple[DataPoint, ...]
    labels: tuple[RulLabel, ...]
    _by_equipment: dict[str, list[DataPoint]] = field(default_factory=dict)
    _by_sensor: dict[str, list[DataPoint]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        by_eq: dict[str, list[DataPoint]] = {}
        by_s: dict[str, list[DataPoint]] = {}
        for p in self.points:
            by_eq.setdefault(p.equipment_id, []).append(p)
            by_s.setdefault(p.sensor_id, []).append(p)
        object.__setattr__(self, "_by_equipment", by_eq)
        object.__setattr__(self, "_by_sensor", by_s)

    def filter_by_equipment(self, eq_id: str) -> tuple[DataPoint, ...]:
        """按设备过滤数据点。"""
        return tuple(self._by_equipment.get(eq_id, []))

    def filter_by_sensor(self, sensor_id: str) -> tuple[DataPoint, ...]:
        """按测点过滤数据点。"""
        return tuple(self._by_sensor.get(sensor_id, []))

    def filter_anomalous(self) -> tuple[DataPoint, ...]:
        """返回所有异常数据点。"""
        return tuple(p for p in self.points if p.is_anomalous)

    def size(self) -> int:
        """数据点总数。"""
        return len(self.points)

    @classmethod
    def empty(cls) -> GeneratedDataset:
        """空数据集（占位用）。"""
        return cls(
            manifest=DatasetManifest(
                version="0.0.0-placeholder",
                generated_at=datetime.now(),
                seed=0,
                scenario_ids=(),
                equipment_ids=(),
                total_points=0,
                fault_modes=(),
                sha256="0" * 64,
            ),
            points=(),
            labels=(),
        )