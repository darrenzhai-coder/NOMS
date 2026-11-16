"""仿真场景 v1 骨架的单元测试（F-DATA-01、M1-05）。

覆盖：Metric unit/range、SensorSpec.from_metric、ScenarioSpec 校验、
DegradationKind 五种退化函数、边界值。
"""

from __future__ import annotations

import math
import random

import pytest

from nom.domain.scenario import (
    DegradationFunction,
    DegradationKind,
    Metric,
    ScenarioKind,
    ScenarioSpec,
    SensorSpec,
)

pytestmark = pytest.mark.unit


# ===========================================================================
# Metric
# ===========================================================================


class TestMetric:
    """7 个指标的 unit/range 与文档 §4.4 数据字典一致。"""

    _METRIC_EXPECTED: list[tuple[Metric, str, float, float]] = [
        (Metric.VIBRATION_RMS, "mm/s RMS", 0.0, 50.0),
        (Metric.TEMPERATURE, "℃", -20.0, 200.0),
        (Metric.PRESSURE, "MPa", 0.0, 25.0),
        (Metric.FLOW, "m\u00b3/h", 0.0, 10000.0),
        (Metric.CURRENT, "A", 0.0, 2000.0),
        (Metric.VOLTAGE, "V", 0.0, 15000.0),
        (Metric.NOISE, "dB(A)", 0.0, 130.0),
    ]

    def test_metric_count(self) -> None:
        assert len(set(Metric)) == 7

    @pytest.mark.parametrize("metric, unit, lo, hi", _METRIC_EXPECTED)
    def test_unit_and_range(
        self,
        metric: Metric,
        unit: str,
        lo: float,
        hi: float,
    ) -> None:
        assert metric.unit() == unit
        assert metric.range_min() == lo
        assert metric.range_max() == hi

    def test_range_min_lt_max(self) -> None:
        for m in Metric:
            assert m.range_min() < m.range_max(), f"{m.value} 量程异常"


# ===========================================================================
# SensorSpec
# ===========================================================================


class TestSensorSpec:
    """SensorSpec 构造与 from_metric 工厂。"""

    def test_from_metric_fills_range_and_unit(self) -> None:
        s = SensorSpec.from_metric(
            Metric.VIBRATION_RMS,
            sampling_interval_seconds=60,
            noise_amplitude=0.5,
            noise_seed=42,
        )
        assert s.metric == Metric.VIBRATION_RMS
        assert s.unit == "mm/s RMS"
        assert s.range_min == 0.0
        assert s.range_max == 50.0
        assert s.sampling_interval_seconds == 60
        assert s.noise_amplitude == 0.5
        assert s.noise_seed == 42

    def test_from_metric_temperature_range(self) -> None:
        s = SensorSpec.from_metric(
            Metric.TEMPERATURE,
            sampling_interval_seconds=30,
            noise_amplitude=0.1,
            noise_seed=1,
        )
        assert s.range_min == -20.0
        assert s.range_max == 200.0
        assert s.unit == "℃"

    def test_noise_amplitude_non_negative(self) -> None:
        # 0 是合法的
        s = SensorSpec.from_metric(
            Metric.PRESSURE,
            sampling_interval_seconds=10,
            noise_amplitude=0.0,
            noise_seed=0,
        )
        assert s.noise_amplitude == 0.0

    def test_negative_noise_amplitude_raises(self) -> None:
        with pytest.raises(ValueError, match=r"noise_amplitude"):
            SensorSpec.from_metric(
                Metric.FLOW,
                sampling_interval_seconds=60,
                noise_amplitude=-0.1,
                noise_seed=0,
            )

    def test_zero_sampling_interval_raises(self) -> None:
        with pytest.raises(ValueError, match=r"sampling_interval"):
            SensorSpec.from_metric(
                Metric.CURRENT,
                sampling_interval_seconds=0,
                noise_amplitude=0.1,
                noise_seed=0,
            )

    def test_negative_sampling_interval_raises(self) -> None:
        with pytest.raises(ValueError, match=r"sampling_interval"):
            SensorSpec.from_metric(
                Metric.VOLTAGE,
                sampling_interval_seconds=-1,
                noise_amplitude=0.1,
                noise_seed=0,
            )

    def test_frozen(self) -> None:
        s = SensorSpec.from_metric(
            Metric.NOISE,
            sampling_interval_seconds=60,
            noise_amplitude=0.5,
            noise_seed=1,
            baseline=10.0,
        )
        with pytest.raises((AttributeError, TypeError)):
            s.metric = Metric.CURRENT  # type: ignore[misc]

    def test_baseline_within_range_ok(self) -> None:
        s = SensorSpec.from_metric(
            Metric.VIBRATION_RMS,
            sampling_interval_seconds=60,
            noise_amplitude=0.1,
            noise_seed=1,
            baseline=2.8,
        )
        assert s.baseline == 2.8

    def test_baseline_none_allowed(self) -> None:
        s = SensorSpec.from_metric(
            Metric.PRESSURE,
            sampling_interval_seconds=60,
            noise_amplitude=0.1,
            noise_seed=1,
        )
        assert s.baseline is None

    def test_baseline_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match=r"baseline"):
            SensorSpec.from_metric(
                Metric.VIBRATION_RMS,
                sampling_interval_seconds=60,
                noise_amplitude=0.1,
                noise_seed=1,
                baseline=50.1,
            )


# ===========================================================================
# ScenarioSpec
# ===========================================================================


def _make_sensor(metric: Metric = Metric.VIBRATION_RMS) -> SensorSpec:
    return SensorSpec.from_metric(
        metric,
        sampling_interval_seconds=60,
        noise_amplitude=0.1,
        noise_seed=1,
    )


def _make_scenario(
    kind: ScenarioKind = ScenarioKind.NORMAL,
    fault_mode_code: str | None = None,
    sensors: tuple[SensorSpec, ...] | None = None,
    **overrides,
) -> ScenarioSpec:
    defaults = {
        "id": "SC-001",
        "kind": kind,
        "name_zh": "正常运行",
        "description": "正常工况基线",
        "equipment_model": "ISW-80-160",
        "duration_seconds": 3600,
        "fault_mode_code": fault_mode_code,
        "sensors": (_make_sensor(),),
        "params": {},
    }
    defaults.update(overrides)
    if sensors is not None:
        defaults["sensors"] = sensors
    return ScenarioSpec(**defaults)  # type: ignore[arg-type]


class TestScenarioSpec:
    """ScenarioSpec 构造与校验。"""

    def test_normal_construction(self) -> None:
        s = _make_scenario()
        assert s.kind == ScenarioKind.NORMAL
        assert s.fault_mode_code is None
        assert len(s.sensors) == 1

    def test_gradual_with_fault_code(self) -> None:
        s = _make_scenario(
            kind=ScenarioKind.GRADUAL,
            fault_mode_code="PUMP_BEARING_WEAR",
        )
        assert s.kind == ScenarioKind.GRADUAL
        assert s.fault_mode_code == "PUMP_BEARING_WEAR"

    def test_abrupt_with_fault_code(self) -> None:
        s = _make_scenario(
            kind=ScenarioKind.ABRUPT,
            fault_mode_code="VALVE_STUCK",
        )
        assert s.kind == ScenarioKind.ABRUPT
        assert s.fault_mode_code == "VALVE_STUCK"

    def test_gradual_missing_fault_code_raises(self) -> None:
        with pytest.raises(ValueError, match=r"fault_mode_code"):
            _make_scenario(kind=ScenarioKind.GRADUAL, fault_mode_code=None)

    def test_abrupt_missing_fault_code_raises(self) -> None:
        with pytest.raises(ValueError, match=r"fault_mode_code"):
            _make_scenario(kind=ScenarioKind.ABRUPT, fault_mode_code=None)

    def test_normal_with_fault_code_raises(self) -> None:
        with pytest.raises(ValueError, match=r"NORMAL.*fault_mode_code"):
            _make_scenario(
                kind=ScenarioKind.NORMAL,
                fault_mode_code="SOME_FAULT",
            )

    def test_empty_sensors_raises(self) -> None:
        with pytest.raises(ValueError, match=r"sensors.*至少"):
            _make_scenario(sensors=())

    def test_zero_duration_raises(self) -> None:
        with pytest.raises(ValueError, match=r"duration_seconds"):
            _make_scenario(duration_seconds=0)

    def test_negative_duration_raises(self) -> None:
        with pytest.raises(ValueError, match=r"duration_seconds"):
            _make_scenario(duration_seconds=-100)

    def test_multiple_sensors(self) -> None:
        sensors = tuple(
            _make_sensor(m) for m in (Metric.VIBRATION_RMS, Metric.TEMPERATURE, Metric.PRESSURE)
        )
        s = _make_scenario(sensors=sensors)
        assert len(s.sensors) == 3

    def test_frozen(self) -> None:
        s = _make_scenario()
        with pytest.raises((AttributeError, TypeError)):
            s.name_zh = "X"  # type: ignore[misc]


# ===========================================================================
# DegradationKind — 退化函数
# ===========================================================================


class TestDegradationFunctions:
    """五种退化函数：单调性、收敛性、可复现性。"""

    def _eval(self, kind: DegradationKind, t: float, **params: float) -> float:
        return kind.resolve().evaluate(t, params)

    # ---- LINEAR ----

    def test_linear_monotonic_increasing(self) -> None:
        prev = -1.0
        for t in (0, 10, 20, 50, 100, 200):
            v = self._eval(DegradationKind.LINEAR, t, timescale=100.0)
            assert v >= prev
            prev = v

    def test_linear_at_half_timescale(self) -> None:
        v = self._eval(DegradationKind.LINEAR, 50.0, timescale=100.0)
        assert math.isclose(v, 0.5, rel_tol=1e-9)

    def test_linear_at_full_timescale(self) -> None:
        v = self._eval(DegradationKind.LINEAR, 100.0, timescale=100.0)
        assert math.isclose(v, 1.0, rel_tol=1e-9)

    def test_linear_beyond_timescale(self) -> None:
        v = self._eval(DegradationKind.LINEAR, 200.0, timescale=100.0)
        assert math.isclose(v, 1.0, rel_tol=1e-9)

    # ---- EXPONENTIAL ----

    def test_exponential_monotonic_increasing(self) -> None:
        prev = -1.0
        for t in (0, 10, 20, 50, 100, 200, 500):
            v = self._eval(DegradationKind.EXPONENTIAL, t, timescale=100.0)
            assert v >= prev
            prev = v

    def test_exponential_converges_to_one(self) -> None:
        v = self._eval(DegradationKind.EXPONENTIAL, 1000.0, timescale=100.0)
        assert v > 0.999
        assert v <= 1.0

    def test_exponential_at_one_timescale(self) -> None:
        v = self._eval(DegradationKind.EXPONENTIAL, 100.0, timescale=100.0)
        expected = 1.0 - math.exp(-1)
        assert math.isclose(v, expected, rel_tol=1e-9)

    # ---- LOGISTIC ----

    def test_logistic_monotonic_increasing(self) -> None:
        prev = -1.0
        for t in range(0, 300, 10):
            v = self._eval(DegradationKind.LOGISTIC, t, inflection=150.0, steepness=20.0)
            assert v >= prev
            prev = v

    def test_logistic_s_curve(self) -> None:
        # S 曲线：t << inflection 趋近 0，t >> inflection 趋近 1
        lo = self._eval(DegradationKind.LOGISTIC, 50.0, inflection=150.0, steepness=20.0)
        mid = self._eval(DegradationKind.LOGISTIC, 150.0, inflection=150.0, steepness=20.0)
        hi = self._eval(DegradationKind.LOGISTIC, 250.0, inflection=150.0, steepness=20.0)
        assert lo < 0.1
        assert math.isclose(mid, 0.5, rel_tol=1e-9)
        assert hi > 0.9

    def test_logistic_steeper_is_sharper(self) -> None:
        steep = self._eval(DegradationKind.LOGISTIC, 155.0, inflection=150.0, steepness=5.0)
        shallow = self._eval(DegradationKind.LOGISTIC, 155.0, inflection=150.0, steepness=50.0)
        assert steep > shallow

    # ---- STEP ----

    def test_step_before(self) -> None:
        v = self._eval(DegradationKind.STEP, 99.0, step_at=100.0)
        assert v == 0.0

    def test_step_at(self) -> None:
        v = self._eval(DegradationKind.STEP, 100.0, step_at=100.0)
        assert v == 1.0

    def test_step_after(self) -> None:
        v = self._eval(DegradationKind.STEP, 200.0, step_at=100.0)
        assert v == 1.0

    # ---- RANDOM_WALK ----

    def test_random_walk_deterministic_with_seed(self) -> None:
        """相同种子产生相同序列：两个独立实例产出一致（C-ARCH-04）。"""
        fn1 = DegradationKind.RANDOM_WALK.resolve()
        fn2 = DegradationKind.RANDOM_WALK.resolve()
        vals1 = [fn1.evaluate(float(i), {"sigma": 0.05, "seed": 42}) for i in range(1, 101)]
        vals2 = [fn2.evaluate(float(i), {"sigma": 0.05, "seed": 42}) for i in range(1, 101)]
        assert vals1 == vals2

    def test_random_walk_different_seeds_differ(self) -> None:
        fn_a = DegradationKind.RANDOM_WALK.resolve()
        fn_b = DegradationKind.RANDOM_WALK.resolve()
        vals_a = [fn_a.evaluate(float(i), {"sigma": 0.1, "seed": 1}) for i in range(1, 100)]
        vals_b = [fn_b.evaluate(float(i), {"sigma": 0.1, "seed": 2}) for i in range(1, 100)]
        assert vals_a != vals_b

    def test_random_walk_bounded(self) -> None:
        fn = DegradationKind.RANDOM_WALK.resolve()
        for i in range(1, 500):
            v = fn.evaluate(float(i), {"sigma": 0.5, "seed": 7})
            assert 0.0 <= v <= 1.0, f"t={i}, v={v} 越界"

    def test_random_walk_does_not_use_global_random(self) -> None:
        """固定全局种子不应影响 RANDOM_WALK 结果（C-ARCH-04）。"""
        random.seed(999)
        fn_before = DegradationKind.RANDOM_WALK.resolve()
        vals_before = [
            fn_before.evaluate(float(i), {"sigma": 0.05, "seed": 42}) for i in range(1, 50)
        ]
        random.seed(999)  # 重置全局种子
        fn_after = DegradationKind.RANDOM_WALK.resolve()
        vals_after = [
            fn_after.evaluate(float(i), {"sigma": 0.05, "seed": 42}) for i in range(1, 50)
        ]
        assert vals_before == vals_after

    # ---- Protocol 合规 ----

    def test_all_kinds_implement_protocol(self) -> None:
        for kind in DegradationKind:
            fn = kind.resolve()
            assert isinstance(fn, DegradationFunction)


# ===========================================================================
# 边界值
# ===========================================================================


class TestBoundaryValues:
    """边界值：t=0 → 0，t→∞ → 1，负 t → 0。"""

    def _eval(self, kind: DegradationKind, t: float, **params: float) -> float:
        return kind.resolve().evaluate(t, params)

    @pytest.mark.parametrize("kind", list(DegradationKind))
    def test_zero_time_returns_zero(self, kind: DegradationKind) -> None:
        params = self._default_params(kind)
        v = self._eval(kind, 0.0, **params)
        assert v == 0.0, f"{kind.value}: t=0 → {v}"

    @pytest.mark.parametrize("kind", list(DegradationKind))
    def test_negative_time_returns_zero(self, kind: DegradationKind) -> None:
        params = self._default_params(kind)
        v = self._eval(kind, -100.0, **params)
        assert v == 0.0, f"{kind.value}: t=-100 → {v}"

    @pytest.mark.parametrize(
        "kind",
        [k for k in DegradationKind if k != DegradationKind.RANDOM_WALK],
    )
    def test_large_time_returns_one(self, kind: DegradationKind) -> None:
        params = self._default_params(kind)
        v = self._eval(kind, 1e9, **params)
        assert math.isclose(v, 1.0, rel_tol=1e-9), f"{kind.value}: t=1e9 → {v}"

    @staticmethod
    def _default_params(kind: DegradationKind) -> dict[str, float]:
        if kind == DegradationKind.LINEAR:
            return {"timescale": 100.0}
        if kind == DegradationKind.EXPONENTIAL:
            return {"timescale": 100.0}
        if kind == DegradationKind.LOGISTIC:
            return {"inflection": 150.0, "steepness": 20.0}
        if kind == DegradationKind.STEP:
            return {"step_at": 100.0}
        if kind == DegradationKind.RANDOM_WALK:
            return {"sigma": 0.05, "seed": 42}
        raise ValueError(f"未知类型: {kind}")


# ===========================================================================
# ScenarioKind
# ===========================================================================


class TestScenarioKind:
    def test_values(self) -> None:
        assert set(ScenarioKind) == {
            ScenarioKind.NORMAL,
            ScenarioKind.GRADUAL,
            ScenarioKind.ABRUPT,
            ScenarioKind.COMMON_CAUSE,
        }


# ===========================================================================
# DegradationKind
# ===========================================================================


class TestDegradationKindEnum:
    def test_values(self) -> None:
        assert set(DegradationKind) == {
            DegradationKind.LINEAR,
            DegradationKind.EXPONENTIAL,
            DegradationKind.LOGISTIC,
            DegradationKind.STEP,
            DegradationKind.RANDOM_WALK,
        }
