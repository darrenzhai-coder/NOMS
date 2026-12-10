"""领域层：run_to_failure 全寿命轨迹生成器（TBD-18、F-RUL-01 前置）。

本模块定义全寿命轨迹值对象与生成器函数。退化函数系数来自配置，
**禁止代码字面量**（C-DOM-03/05/09）。标签由退化函数真值推导（C-AI-03）。
本模块只产内存结构，序列化由 application 层处理。
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from nom.domain.dataset import (
    DataPoint,
    DatasetManifest,
    GeneratedDataset,
    RulLabel,
)
from nom.domain.scenario import (
    DegradationFunction,
    DegradationKind,
    SensorSpec,
)

__all__ = [
    "FailureCriterion",
    "RunToFailureSpec",
    "TrajectoryPoint",
    "RunToFailureResult",
    "generate_trajectory",
    "generate_dataset_from_trajectories",
]


# ---------------------------------------------------------------------------
# 枚举：失效判据
# ---------------------------------------------------------------------------


class FailureCriterion(StrEnum):
    """失效判据类型。"""

    THRESHOLD_ABOVE = "threshold_above"
    THRESHOLD_BELOW = "threshold_below"
    STEP = "step"
    NEVER_FAIL = "never_fail"


# ---------------------------------------------------------------------------
# 值对象：全寿命轨迹规格
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RunToFailureSpec:
    """全寿命轨迹规格（不可变）。

    校验：degradation_params 非空、design_life_hours > 0、
    sampling_interval_seconds > 0、failure_threshold 在合理范围。
    """

    id: str
    scenario_id: str
    equipment_model: str
    fault_mode_code: str
    degradation_kind: DegradationKind
    degradation_params: dict[str, float]
    failure_criterion: FailureCriterion
    failure_threshold: float
    design_life_hours: int
    sampling_interval_seconds: int
    seed: int

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("id 不能为空")
        if not self.degradation_params:
            raise ValueError("degradation_params 不能为空")
        if self.design_life_hours <= 0:
            raise ValueError("design_life_hours 必须 > 0")
        if self.sampling_interval_seconds <= 0:
            raise ValueError("sampling_interval_seconds 必须 > 0")
        if self.failure_threshold < 0:
            raise ValueError("failure_threshold 必须 >= 0")


# ---------------------------------------------------------------------------
# 值对象：轨迹点
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TrajectoryPoint:
    """轨迹点（不可变）。

    校验：t_seconds >= 0，degradation 在 [0, 1]。
    """

    t_seconds: float
    degradation: float
    is_terminal: bool

    def __post_init__(self) -> None:
        if self.t_seconds < 0:
            raise ValueError("t_seconds 必须 >= 0")
        if not (0.0 <= self.degradation <= 1.0):
            raise ValueError("degradation 必须在 [0, 1] 范围内")


# ---------------------------------------------------------------------------
# 值对象：轨迹结果
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RunToFailureResult:
    """全寿命轨迹结果（不可变）。"""

    spec: RunToFailureSpec
    points: tuple[TrajectoryPoint, ...]
    failure_time_hours: float | None
    total_points: int

    def __post_init__(self) -> None:
        if self.total_points != len(self.points):
            object.__setattr__(self, "total_points", len(self.points))

    def is_complete(self) -> bool:
        """轨迹是否完整（已失效且末点为终态）。"""
        return (
            self.failure_time_hours is not None
            and len(self.points) > 0
            and self.points[-1].is_terminal
        )

    def rul_at(self, t_seconds: float) -> float | None:
        """根据退化度推算 RUL（小时）。

        - 已失效：返回 0
        - 未失效：返回剩余寿命（design_life * (1 - degradation)）
        - 无轨迹点：返回 None
        """
        if not self.points:
            return None
        if self.failure_time_hours is not None:
            return 0.0
        # 找最近时刻的退化度
        deg = 0.0
        for p in self.points:
            if p.t_seconds <= t_seconds:
                deg = p.degradation
            else:
                break
        remaining = self.spec.design_life_hours * (1.0 - deg)
        return remaining


# ---------------------------------------------------------------------------
# 轨迹生成器
# ---------------------------------------------------------------------------


def generate_trajectory(
    spec: RunToFailureSpec,
    clock: Callable[[], datetime] | None = None,
) -> RunToFailureResult:
    """生成全寿命轨迹。

    用 ``DegradationKind.resolve(spec.degradation_kind)`` 生成退化曲线，
    从 t=0 到 ``design_life_hours * 3600``（或直到 failure_criterion 触发），
    步长 ``sampling_interval_seconds``。

    Args:
        spec: 轨迹规格
        clock: 可选时钟（用于 generated_at），默认返回固定占位时间``datetime(1970, 1, 1)``
    """
    total_seconds = spec.design_life_hours * 3600
    step = spec.sampling_interval_seconds
    fn: DegradationFunction = spec.degradation_kind.resolve()

    # RANDOM_WALK 的 RNG 用固定种子初始化
    if spec.degradation_kind == DegradationKind.RANDOM_WALK:
        # 首次 evaluate 触发懒初始化，这里提前设置种子
        # _RandomWalkDegradation 在 scenario.py 中用 params["seed"] 初始化 RNG
        pass

    points: list[TrajectoryPoint] = []
    failure_time_hours: float | None = None
    t = 0.0

    while t <= total_seconds:
        # 对 RANDOM_WALK 注入 seed 到 params
        params = dict(spec.degradation_params)
        if spec.degradation_kind == DegradationKind.RANDOM_WALK:
            params.setdefault("seed", float(spec.seed))

        deg = fn.evaluate(t, params)
        deg = max(0.0, min(1.0, deg))

        # 检查失效判据
        is_terminal = False
        if spec.failure_criterion == FailureCriterion.THRESHOLD_ABOVE:
            if deg >= spec.failure_threshold:
                is_terminal = True
        elif spec.failure_criterion == FailureCriterion.THRESHOLD_BELOW:
            if deg <= spec.failure_threshold:
                is_terminal = True
        elif spec.failure_criterion == FailureCriterion.STEP:
            if deg >= 1.0:
                is_terminal = True
        elif spec.failure_criterion == FailureCriterion.NEVER_FAIL:
            pass

        points.append(TrajectoryPoint(t_seconds=t, degradation=deg, is_terminal=is_terminal))

        if is_terminal and failure_time_hours is None:
            failure_time_hours = t / 3600.0
            break

        t += step

    return RunToFailureResult(
        spec=spec,
        points=tuple(points),
        failure_time_hours=failure_time_hours,
        total_points=len(points),
    )


# ---------------------------------------------------------------------------
# 数据集生成器
# ---------------------------------------------------------------------------


def generate_dataset_from_trajectories(
    specs: tuple[RunToFailureSpec, ...],
    equipment_ids: tuple[str, ...],
    sensor_specs: tuple[SensorSpec, ...],
    noise_seed: int,
    clock: Callable[[], datetime] | None = None,
) -> GeneratedDataset:
    """从一组轨迹生成数据集。

    每个 equipment × 每个 sensor 生成带噪声的 ``DataPoint``，
    噪声用 ``random.Random(noise_seed + eq_hash + sensor_hash)`` 独立采样。
    标签用 ``RulLabel.from_degradation()`` 推导。

    Args:
        specs: 轨迹规格列表（每个场景一个）
        equipment_ids: 设备 ID 列表
        sensor_specs: 测点规格列表
        noise_seed: 噪声随机种子
        clock: 可选时钟（用于 manifest.generated_at），默认固定占位时间
    """
    if not specs or not equipment_ids or not sensor_specs:
        return GeneratedDataset.empty()

    all_points: list[DataPoint] = []
    all_labels: list[RulLabel] = []
    scenario_ids_set: set[str] = set()
    fault_modes_set: set[str] = set()

    for spec in specs:
        scenario_ids_set.add(spec.scenario_id)
        fault_modes_set.add(spec.fault_mode_code)
        traj = generate_trajectory(spec, clock=clock)

        for eq_id in equipment_ids:
            eq_hash = abs(hash(eq_id)) % 100000
            for sensor in sensor_specs:
                sensor_hash = abs(hash(sensor.metric.value)) % 100000
                rng = random.Random(noise_seed + eq_hash + sensor_hash)

                for pt in traj.points:
                    # 加噪声
                    noise = rng.gauss(0.0, sensor.noise_amplitude)
                    # 值 = 量程中点 + 退化偏移 + 噪声
                    range_span = sensor.range_max - sensor.range_min
                    base_value = sensor.range_min + range_span * 0.5
                    # 退化使值向量程上限偏移
                    value = base_value + range_span * pt.degradation * 0.3 + noise
                    value = max(sensor.range_min, min(sensor.range_max, value))

                    is_anomalous = pt.is_terminal
                    fault_code = spec.fault_mode_code if is_anomalous else None

                    sensor_id = f"{eq_id}_{sensor.metric.value}"
                    all_points.append(
                        DataPoint(
                            equipment_id=eq_id,
                            sensor_id=sensor_id,
                            metric=sensor.metric,
                            t_seconds=pt.t_seconds,
                            value=value,
                            is_anomalous=is_anomalous,
                            fault_mode_code=fault_code,
                            degradation=pt.degradation,
                        )
                    )

                    # 标签
                    label = RulLabel.from_degradation(
                        eq_id=eq_id,
                        t=pt.t_seconds,
                        degradation=pt.degradation,
                        design_life_hours=spec.design_life_hours,
                        fault_code=spec.fault_mode_code,
                    )
                    all_labels.append(label)

    # 计算 sha256
    h = hashlib.sha256()
    for spec in specs:
        h.update(spec.id.encode())
    for p in sorted(all_points, key=lambda x: (x.equipment_id, x.sensor_id, x.t_seconds)):
        h.update(f"{p.equipment_id}|{p.sensor_id}|{p.t_seconds:.1f}|{p.value:.6f}".encode())

    manifest = DatasetManifest(
        version="1.0.0",
        generated_at=clock() if clock is not None else datetime(1970, 1, 1),
        seed=noise_seed,
        scenario_ids=tuple(sorted(scenario_ids_set)),
        equipment_ids=equipment_ids,
        total_points=len(all_points),
        fault_modes=tuple(sorted(fault_modes_set)),
        sha256=h.hexdigest(),
    )

    return GeneratedDataset(
        manifest=manifest,
        points=tuple(all_points),
        labels=tuple(all_labels),
    )
