"""黄金数据集回归基线的单元测试（C-TEST-04、M1-08）。

覆盖：GoldenAssertion 评估、GoldenScenario 构造、GoldenSuite 查询、
evaluate_suite、区间计算函数、边界值。
"""

from __future__ import annotations

import math
from datetime import UTC, datetime

import pytest

from nom.domain.dataset import DatasetManifest
from nom.domain.fault import Severity
from nom.domain.golden import (
    AssertionKind,
    GoldenAssertion,
    GoldenScenario,
    GoldenSuite,
    RegressionResult,
    SuiteReport,
    compute_confidence_interval,
    compute_false_alarm_rate,
    compute_interval_coverage,
    compute_recall_rate,
    compute_rul_metrics,
    evaluate_suite,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)

_TOLERANCE = 1e-9


def _make_manifest(**overrides) -> DatasetManifest:
    defaults = {
        "version": "1.0.0",
        "generated_at": _NOW,
        "seed": 42,
        "scenario_ids": ("sc1", "sc2"),
        "equipment_ids": ("e1", "e2"),
        "total_points": 100,
        "fault_modes": ("FM1", "FM2"),
        "sha256": "a" * 64,
    }
    defaults.update(overrides)
    return DatasetManifest(**defaults)


def _make_assertion(
    kind: AssertionKind = AssertionKind.RECALL_RATE,
    **overrides,
) -> GoldenAssertion:
    defaults = {
        "kind": kind,
        "metric": "recall",
        "lower_bound": 0.8,
        "upper_bound": 1.0,
        "description": "召回率断言",
    }
    defaults.update(overrides)
    return GoldenAssertion(**defaults)


def _make_scenario(
    scenario_id: str = "sc1",
    **overrides,
) -> GoldenScenario:
    defaults = {
        "id": scenario_id,
        "description": "测试场景",
        "scenario_spec_id": "spec1",
        "fault_mode_code": "FM1",
        "expected_severity": Severity.MAJOR,
        "assertions": (_make_assertion(),),
    }
    defaults.update(overrides)
    return GoldenScenario(**defaults)


def _make_suite(**overrides) -> GoldenSuite:
    defaults = {
        "version": "1.0.0",
        "generated_at": _NOW,
        "seed": 42,
        "scenarios": (_make_scenario(),),
        "manifest": _make_manifest(),
    }
    defaults.update(overrides)
    return GoldenSuite(**defaults)


# ---------------------------------------------------------------------------
# AssertionKind
# ---------------------------------------------------------------------------


class TestAssertionKind:
    def test_values(self) -> None:
        assert AssertionKind.RECALL_RATE.value == "recall_rate"
        assert AssertionKind.FALSE_ALARM_RATE.value == "false_alarm_rate"
        assert AssertionKind.HEALTH_SCORE_MIN.value == "health_score_min"
        assert AssertionKind.RUL_MAE.value == "rul_mae"
        assert AssertionKind.RUL_INTERVAL_COVERAGE.value == "rul_interval_coverage"
        assert AssertionKind.RUL_BIAS.value == "rul_bias"


# ---------------------------------------------------------------------------
# GoldenAssertion
# ---------------------------------------------------------------------------


class TestGoldenAssertion:
    def test_construction(self) -> None:
        a = _make_assertion()
        assert a.kind == AssertionKind.RECALL_RATE
        assert a.lower_bound == 0.8
        assert a.upper_bound == 1.0

    def test_evaluate_inside_pass(self) -> None:
        a = _make_assertion()
        assert a.evaluate(0.9) is True

    def test_evaluate_at_lower_bound_pass(self) -> None:
        a = _make_assertion()
        assert a.evaluate(0.8) is True

    def test_evaluate_at_upper_bound_pass(self) -> None:
        a = _make_assertion()
        assert a.evaluate(1.0) is True

    def test_evaluate_below_fail(self) -> None:
        a = _make_assertion()
        assert a.evaluate(0.7) is False

    def test_evaluate_above_fail(self) -> None:
        a = _make_assertion()
        assert a.evaluate(1.1) is False

    def test_evaluate_with_tolerance_pass(self) -> None:
        a = _make_assertion()
        # 略低于下限，但在容差内
        assert a.evaluate(0.8 - _TOLERANCE / 2) is True
        # 略高于上限，但在容差内
        assert a.evaluate(1.0 + _TOLERANCE / 2) is True

    def test_evaluate_nan_fail(self) -> None:
        a = _make_assertion()
        assert a.evaluate(float("nan")) is False

    def test_evaluate_inf_fail(self) -> None:
        a = _make_assertion()
        assert a.evaluate(float("inf")) is False

    def test_lower_bound_greater_than_upper_bound_fails(self) -> None:
        with pytest.raises(ValueError, match=r"lower_bound"):
            _make_assertion(lower_bound=1.0, upper_bound=0.5)

    def test_nan_lower_bound_fails(self) -> None:
        with pytest.raises(ValueError, match=r"NaN"):
            _make_assertion(lower_bound=float("nan"))

    def test_inf_upper_bound_fails(self) -> None:
        with pytest.raises(ValueError, match=r"Inf"):
            _make_assertion(upper_bound=float("inf"))

    def test_frozen(self) -> None:
        a = _make_assertion()
        with pytest.raises((AttributeError, TypeError)):
            a.lower_bound = 0.5


# ---------------------------------------------------------------------------
# GoldenScenario
# ---------------------------------------------------------------------------


class TestGoldenScenario:
    def test_construction(self) -> None:
        s = _make_scenario()
        assert s.id == "sc1"
        assert len(s.assertions) == 1

    def test_multiple_assertions(self) -> None:
        s = _make_scenario(
            assertions=(
                _make_assertion(kind=AssertionKind.RECALL_RATE),
                _make_assertion(
                    kind=AssertionKind.FALSE_ALARM_RATE, lower_bound=0.0, upper_bound=0.1
                ),
            )
        )
        assert len(s.assertions) == 2

    def test_empty_assertions_fails(self) -> None:
        with pytest.raises(ValueError, match=r"assertions 至少需要"):
            _make_scenario(assertions=())

    def test_frozen(self) -> None:
        s = _make_scenario()
        with pytest.raises((AttributeError, TypeError)):
            s.id = "changed"


# ---------------------------------------------------------------------------
# GoldenSuite
# ---------------------------------------------------------------------------


class TestGoldenSuite:
    def test_construction(self) -> None:
        suite = _make_suite()
        assert suite.version == "1.0.0"
        assert suite.size() == 1

    def test_get_found(self) -> None:
        suite = _make_suite()
        s = suite.get("sc1")
        assert s is not None
        assert s.id == "sc1"

    def test_get_not_found(self) -> None:
        suite = _make_suite()
        assert suite.get("nonexistent") is None

    def test_all_assertions(self) -> None:
        scenario1 = _make_scenario(
            scenario_id="sc1",
            assertions=(
                _make_assertion(kind=AssertionKind.RECALL_RATE),
                _make_assertion(kind=AssertionKind.FALSE_ALARM_RATE),
            ),
        )
        scenario2 = _make_scenario(
            scenario_id="sc2",
            assertions=(_make_assertion(kind=AssertionKind.HEALTH_SCORE_MIN),),
        )
        suite = GoldenSuite(
            version="1.0.0",
            generated_at=_NOW,
            seed=42,
            scenarios=(scenario1, scenario2),
            manifest=_make_manifest(),
        )
        all_a = suite.all_assertions()
        assert len(all_a) == 3

    def test_empty(self) -> None:
        suite = GoldenSuite.empty()
        assert suite.size() == 0
        assert suite.version == "0.0.0-placeholder"
        assert suite.get("anything") is None
        assert len(suite.all_assertions()) == 0


# ---------------------------------------------------------------------------
# evaluate_suite
# ---------------------------------------------------------------------------


class TestEvaluateSuite:
    def test_all_pass(self) -> None:
        scenario = _make_scenario(
            assertions=(
                _make_assertion(kind=AssertionKind.RECALL_RATE, lower_bound=0.8, upper_bound=1.0),
            ),
        )
        suite = _make_suite(scenarios=(scenario,))
        metrics = {"sc1.recall_rate": 0.9}
        report = evaluate_suite(suite, metrics)
        assert report.ok() is True
        assert report.passed_count == 1
        assert report.failed_count == 0
        assert report.total_count == 1

    def test_partial_fail(self) -> None:
        scenario = _make_scenario(
            assertions=(
                _make_assertion(kind=AssertionKind.RECALL_RATE, lower_bound=0.8, upper_bound=1.0),
                _make_assertion(
                    kind=AssertionKind.FALSE_ALARM_RATE, lower_bound=0.0, upper_bound=0.1
                ),
            ),
        )
        suite = _make_suite(scenarios=(scenario,))
        metrics = {
            "sc1.recall_rate": 0.9,
            "sc1.false_alarm_rate": 0.2,  # 超过上限
        }
        report = evaluate_suite(suite, metrics)
        assert report.ok() is False
        assert report.passed_count == 1
        assert report.failed_count == 1
        assert len(report.failures()) == 1

    def test_missing_metrics_fail(self) -> None:
        scenario = _make_scenario(
            assertions=(_make_assertion(kind=AssertionKind.RECALL_RATE),),
        )
        suite = _make_suite(scenarios=(scenario,))
        report = evaluate_suite(suite, {})
        assert report.ok() is False
        assert report.failed_count == 1
        assert report.results[0].actual == float("inf")

    def test_multiple_scenarios(self) -> None:
        scenario1 = _make_scenario(
            scenario_id="sc1",
            assertions=(_make_assertion(kind=AssertionKind.RECALL_RATE),),
        )
        scenario2 = _make_scenario(
            scenario_id="sc2",
            assertions=(
                _make_assertion(
                    kind=AssertionKind.HEALTH_SCORE_MIN, lower_bound=0.7, upper_bound=1.0
                ),
            ),
        )
        suite = GoldenSuite(
            version="1.0.0",
            generated_at=_NOW,
            seed=42,
            scenarios=(scenario1, scenario2),
            manifest=_make_manifest(),
        )
        metrics = {
            "sc1.recall_rate": 0.85,
            "sc2.health_score_min": 0.75,
        }
        report = evaluate_suite(suite, metrics)
        assert report.ok() is True
        assert report.total_count == 2


# ---------------------------------------------------------------------------
# compute_confidence_interval
# ---------------------------------------------------------------------------


class TestComputeConfidenceInterval:
    def test_n1_returns_mean(self) -> None:
        lower, upper = compute_confidence_interval((5.0,))
        assert lower == 5.0
        assert upper == 5.0

    def test_n2_correct(self) -> None:
        # 样本 [1, 3]：mean=2, std=sqrt(2), n=2, t=12.706, margin=12.706*sqrt(2)/1.414=12.706
        lower, upper = compute_confidence_interval((1.0, 3.0))
        assert lower == pytest.approx(2.0 - 12.706, rel=1e-3)
        assert upper == pytest.approx(2.0 + 12.706, rel=1e-3)

    def test_empty_returns_inf(self) -> None:
        lower, upper = compute_confidence_interval(())
        assert lower == float("inf")
        assert upper == float("inf")

    def test_n30_normal_approximation(self) -> None:
        # 30 个相同值
        values = (10.0,) * 30
        lower, upper = compute_confidence_interval(values)
        assert lower == 10.0
        assert upper == 10.0

    def test_unsupported_confidence_fails(self) -> None:
        with pytest.raises(ValueError, match=r"仅支持"):
            compute_confidence_interval((1.0, 2.0), confidence=0.99)


# ---------------------------------------------------------------------------
# compute_recall_rate
# ---------------------------------------------------------------------------


class TestComputeRecallRate:
    def test_normal(self) -> None:
        assert compute_recall_rate(tp=80, fn=20) == pytest.approx(0.8)

    def test_perfect(self) -> None:
        assert compute_recall_rate(tp=100, fn=0) == 1.0

    def test_zero_denominator(self) -> None:
        assert compute_recall_rate(tp=0, fn=0) == 0.0

    def test_zero_tp(self) -> None:
        assert compute_recall_rate(tp=0, fn=50) == 0.0


# ---------------------------------------------------------------------------
# compute_false_alarm_rate
# ---------------------------------------------------------------------------


class TestComputeFalseAlarmRate:
    def test_normal(self) -> None:
        assert compute_false_alarm_rate(fp=10, tn=90) == pytest.approx(0.1)

    def test_zero_denominator(self) -> None:
        assert compute_false_alarm_rate(fp=0, tn=0) == 0.0

    def test_zero_fp(self) -> None:
        assert compute_false_alarm_rate(fp=0, tn=100) == 0.0


# ---------------------------------------------------------------------------
# compute_rul_metrics
# ---------------------------------------------------------------------------


class TestComputeRulMetrics:
    def test_normal(self) -> None:
        mae, rmse, bias = compute_rul_metrics((1.0, -1.0, 2.0, -2.0))
        assert mae == pytest.approx(1.5)
        assert rmse == pytest.approx(math.sqrt(2.5))
        assert bias == pytest.approx(0.0)

    def test_empty_returns_inf(self) -> None:
        mae, rmse, bias = compute_rul_metrics(())
        assert mae == float("inf")
        assert rmse == float("inf")
        assert bias == float("inf")

    def test_single_value(self) -> None:
        mae, rmse, bias = compute_rul_metrics((5.0,))
        assert mae == 5.0
        assert rmse == 5.0
        assert bias == 5.0


# ---------------------------------------------------------------------------
# compute_interval_coverage
# ---------------------------------------------------------------------------


class TestComputeIntervalCoverage:
    def test_all_hit(self) -> None:
        predictions = ((0.0, 1.0), (0.0, 2.0))
        actuals = (0.5, 1.5)
        assert compute_interval_coverage(predictions, actuals) == 1.0

    def test_partial_hit(self) -> None:
        predictions = ((0.0, 1.0), (0.0, 1.0))
        actuals = (0.5, 1.5)
        assert compute_interval_coverage(predictions, actuals) == 0.5

    def test_none_hit(self) -> None:
        predictions = ((0.0, 1.0), (0.0, 1.0))
        actuals = (2.0, 3.0)
        assert compute_interval_coverage(predictions, actuals) == 0.0

    def test_empty_predictions(self) -> None:
        assert compute_interval_coverage((), (1.0, 2.0)) == 0.0

    def test_empty_actuals(self) -> None:
        assert compute_interval_coverage(((0.0, 1.0),), ()) == 0.0


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_negative_values_in_confidence_interval(self) -> None:
        # 负值应该正常工作
        lower, upper = compute_confidence_interval((-1.0, 1.0))
        assert lower < upper

    def test_zero_values_in_rul_metrics(self) -> None:
        mae, rmse, bias = compute_rul_metrics((0.0, 0.0, 0.0))
        assert mae == 0.0
        assert rmse == 0.0
        assert bias == 0.0

    def test_large_values_in_coverage(self) -> None:
        predictions = ((0.0, 1e6),)
        actuals = (5e5,)
        assert compute_interval_coverage(predictions, actuals) == 1.0

    def test_negative_actuals_in_coverage(self) -> None:
        predictions = ((-10.0, 0.0),)
        actuals = (-5.0,)
        assert compute_interval_coverage(predictions, actuals) == 1.0

    def test_regression_result_fields(self) -> None:
        assertion = _make_assertion()
        result = RegressionResult(
            assertion=assertion,
            actual=0.9,
            passed=True,
            lower_bound=0.8,
            upper_bound=1.0,
        )
        assert result.actual == 0.9
        assert result.passed is True

    def test_suite_report_failures(self) -> None:
        assertion = _make_assertion(lower_bound=0.9, upper_bound=1.0)
        result = RegressionResult(
            assertion=assertion,
            actual=0.5,
            passed=False,
            lower_bound=0.9,
            upper_bound=1.0,
        )
        report = SuiteReport(
            suite=_make_suite(),
            results=(result,),
            passed_count=0,
            failed_count=1,
            total_count=1,
        )
        assert report.ok() is False
        assert len(report.failures()) == 1
