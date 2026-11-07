"""仿真数据源适配器（F-DATA-01、C-DATA-03/04/05/07）。

用领域层退化函数按场景规格生成退化值，叠加固定种子噪声，
返回端口层 ``TelemetryBatch``。
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from nom.domain.scenario import (
    DegradationFunction,
    DegradationKind,
    Metric,
    ScenarioKind,
    ScenarioSpec,
    SensorSpec,
)
from nom.ports.clock import Clock
from nom.ports.data_source import (
    DataPoint,
    DataSource,
    DataSourceError,
    DataSourceKind,
    TelemetryBatch,
)
from nom.ports.idgen import IdGen

__all__ = ["SimulatedDataSource"]


# ScenarioKind -> DegradationKind 映射
_SCENARIO_TO_DEGRADATION: dict[ScenarioKind, DegradationKind] = {
    ScenarioKind.NORMAL: DegradationKind.LINEAR,
    ScenarioKind.GRADUAL: DegradationKind.LINEAR,
    ScenarioKind.ABRUPT: DegradationKind.STEP,
    ScenarioKind.COMMON_CAUSE: DegradationKind.EXPONENTIAL,
}


# ---------------------------------------------------------------------------
# 内部状态
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class _SimulatedSensorState:
    """仿真测点状态（不可变）。"""

    sensor_id: str
    metric: Metric
    spec: SensorSpec
    fn: DegradationFunction
    params: dict[str, float]
    rng: random.Random
    prev_degradation: float = 0.0


# ---------------------------------------------------------------------------
# 仿真数据源
# ---------------------------------------------------------------------------

class SimulatedDataSource(DataSource):
    """仿真数据源。

    用 ``DegradationKind.resolve()`` 按场景规格生成退化值，
    叠加 ``Random(seed + sensor_hash)`` 噪声。
    """

    __slots__ = ("_clock", "_idgen", "_scenarios", "_seed", "_state")

    def __init__(
        self,
        clock: Clock,
        idgen: IdGen,
        scenarios: tuple[ScenarioSpec, ...],
        seed: int,
    ) -> None:
        self._clock = clock
        self._idgen = idgen
        self._scenarios = scenarios
        self._seed = seed
        self._state: dict[str, dict[str, _SimulatedSensorState]] = {}
        self._build_state()

    def _build_state(self) -> None:
        """构建场景到测点的状态映射。"""
        for scenario in self._scenarios:
            eq_key = scenario.equipment_model  # 用 equipment_model 作为 key
            if eq_key not in self._state:
                self._state[eq_key] = {}
            for sensor in scenario.sensors:
                sensor_id = f"{eq_key}_{sensor.metric.value}"
                deg_kind = _SCENARIO_TO_DEGRADATION.get(scenario.kind, DegradationKind.LINEAR)
                fn = deg_kind.resolve()
                sensor_hash = abs(hash(sensor_id)) % 100000
                rng = random.Random(self._seed + sensor_hash)
                self._state[eq_key][sensor_id] = _SimulatedSensorState(
                    sensor_id=sensor_id,
                    metric=sensor.metric,
                    spec=sensor,
                    fn=fn,
                    params=dict(scenario.params),
                    rng=rng,
                )

    @property
    def kind(self) -> str:
        return DataSourceKind.SIMULATED

    @property
    def is_available(self) -> bool:
        return True

    def query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """查询指定设备、测点、时间区间的遥测数据。

        如果 ``equipment_id`` 不在场景映射中，返回空 batch。
        如果 ``sensor_ids`` 为空，查询场景中全部测点。
        """
        if equipment_id not in self._state:
            return TelemetryBatch(
                equipment_id=equipment_id,
                window_start=start,
                window_end=end,
                points=(),
                quality_source="present",
            )

        sensor_states = self._state[equipment_id]
        target_sensors = sensor_ids if sensor_ids else tuple(sensor_states.keys())
        points: list[DataPoint] = []

        # 用 ISO 时间计算 t_seconds
        start_ts = start.timestamp()
        end_ts = end.timestamp()

        for sid in target_sensors:
            if sid not in sensor_states:
                continue
            st = sensor_states[sid]
            t = start_ts
            while t < end_ts:
                # 计算退化度
                params = dict(st.params)
                if st.spec.metric == Metric.VIBRATION_RMS:
                    # 对振动指标，用 timescale 参数
                    pass
                degradation = st.fn.evaluate(t, params)
                degradation = max(0.0, min(1.0, degradation))
                # 加噪声
                noise = st.rng.gauss(0.0, st.spec.noise_amplitude)
                # 值 = 量程中点 + 退化偏移 + 噪声
                range_span = st.spec.range_max - st.spec.range_min
                base = st.spec.range_min + range_span * 0.5
                value = base + range_span * degradation * 0.3 + noise
                value = max(st.spec.range_min, min(st.spec.range_max, value))

                observed_at = datetime.fromtimestamp(t)
                points.append(
                DataPoint(
                    sensor_id=sid,
                    metric=st.spec.metric.value,
                    observed_at=observed_at,
                    value=value,
                    quality="good",
                )
                )
                t += st.spec.sampling_interval_seconds

        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=tuple(sorted(points, key=lambda p: p.observed_at)),
            quality_source="present",
        )

    def iter_batches(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
        window_seconds: int = 3600,
    ) -> Iterator[TelemetryBatch]:
        """按窗口迭代查询。"""
        current = start.timestamp()
        end_ts = end.timestamp()
        while current < end_ts:
            window_end_ts = min(current + window_seconds, end_ts)
            batch = self.query(
                equipment_id,
                sensor_ids,
                datetime.fromtimestamp(current),
                datetime.fromtimestamp(window_end_ts),
            )
            if batch.points:
                yield batch
            current = window_end_ts

    def close(self) -> None:
        """释放资源（无资源需释放）。"""
        pass