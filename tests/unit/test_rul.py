"""RUL 不确定度量化单元测试（F-RUL-01、GB/T 46129—2025 6.4.4）。

覆盖：RulEstimate/RulMethod/RulEffectivenessResult/RulService/evaluate_rul_effectiveness。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from nom.domain.quality import QualityGrade
from nom.domain.rul import (
    RulEffectivenessResult,
    RulEstimate,
    RulMethod,
    evaluate_rul_effectiveness,
)

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)


def _make_estimate(
    value_hours: float | None = 100.0,
    is_reliable: bool = True,
    method: RulMethod = RulMethod.BOOTSTRAP_CI,
) -> RulEstimate:
    if is_reliable and value_hours is not None:
        return RulEstimate(
            value_hours=value_hours,
            confidence_lower=value_hours * 0.8,
            confidence_upper=value_hours * 1.2,
            uncertainty_method=method,
            data_quality=QualityGrade.GOOD,
            is_reliable=True,
            effective_at=_NOW,
            expires_at=_NOW + timedelta(hours=24),
        )
    return RulEstimate(
        value_hours=None,
        confidence_lower=None,
        confidence_upper=None,
        uncertainty_method=RulMethod.NONE,
        data_quality=QualityGrade.UNKNOWN,
        is_reliable=False,
        effective_at=_NOW,
        expires_at=_NOW + timedelta(hours=24),
    )


class TestRulMethod:
    def test_enum_values(self) -> None:
        assert RulMethod.BOOTSTRAP_CI.value == "bootstrap_ci"
        assert RulMethod.BAYESIAN.value == "bayesian"
        assert RulMethod.NONE.value == "none"


class TestRulEstimate:
    def test_construction(self) -> None:
        r = _make_estimate()
        assert r.value_hours == 100.0
        assert r.confidence_lower == 80.0
        assert r.confidence_upper == 120.0
        assert r.uncertainty_method == RulMethod.BOOTSTRAP_CI
        assert r.data_quality == QualityGrade.GOOD
        assert r.is_reliable is True

    def test_insufficient(self) -> None:
        r = _make_estimate(is_reliable=False)
        assert r.is_insufficient() is True
        assert r.is_estimated() is False
        assert r.value_hours is None
        assert r.confidence_lower is None
        assert r.confidence_upper is None

    def test_estimated_conditions(self) -> None:
        r = _make_estimate(value_hours=50.0, is_reliable=True)
        assert r.is_estimated() is True
        r2 = _make_estimate(value_hours=50.0, is_reliable=False)
        assert r2.is_estimated() is False

    def test_interval_width(self) -> None:
        r = _make_estimate(value_hours=100.0)
        assert r.interval_width() == 40.0
        r2 = _make_estimate(is_reliable=False)
        assert r2.interval_width() is None

    def test_frozen(self) -> None:
        r = _make_estimate()
        with pytest.raises((AttributeError, TypeError)):
            r.value_hours = 200.0  # type: ignore[misc]


class TestRulEffectivenessResult:
    def test_construction(self) -> None:
        result = RulEffectivenessResult(
            interval_coverage=0.95,
            mean_absolute_error=10.0,
            root_mean_squared_error=12.0,
            bias=2.0,
            mean_interval_width=40.0,
            sample_count=10,
        )
        assert result.interval_coverage == 0.95
        assert result.sample_count == 10


class TestEvaluateRulEffectiveness:
    def test_perfect_predictions(self) -> None:
        predictions = ((100.0, 90.0, 110.0), (200.0, 180.0, 220.0))
        actuals = (100.0, 200.0)
        result = evaluate_rul_effectiveness(predictions, actuals)
        assert result.interval_coverage == 1.0
        assert result.mean_absolute_error == 0.0
        assert result.bias == 0.0
        assert result.sample_count == 2

    def test_partial_coverage(self) -> None:
        predictions = ((100.0, 90.0, 110.0), (200.0, 210.0, 230.0))
        actuals = (100.0, 200.0)
        result = evaluate_rul_effectiveness(predictions, actuals)
        assert result.interval_coverage == 0.5

    def test_empty_inputs(self) -> None:
        result = evaluate_rul_effectiveness((), ())
        assert result.interval_coverage == 0.0
        assert result.mean_absolute_error == float("inf")
        assert result.sample_count == 0

    def test_mean_interval_width(self) -> None:
        predictions = ((100.0, 90.0, 110.0), (200.0, 180.0, 220.0))
        actuals = (100.0, 200.0)
        result = evaluate_rul_effectiveness(predictions, actuals)
        assert result.mean_interval_width == 30.0

    def test_bias(self) -> None:
        pos = evaluate_rul_effectiveness(
            ((110.0, 90.0, 130.0), (210.0, 190.0, 230.0)), (100.0, 200.0)
        )
        assert pos.bias == 10.0
        neg = evaluate_rul_effectiveness(
            ((90.0, 70.0, 110.0), (190.0, 170.0, 210.0)), (100.0, 200.0)
        )
        assert neg.bias == -10.0


class TestRulService:
    class _FixedClock:
        def __init__(self, value: datetime) -> None:
            self.value = value

        def now_utc(self) -> datetime:
            return self.value

    def _make_service(self, rul_repo=None):
        from nom.application.rul_service import RulService  # noqa: PLC0415

        return RulService(clock=self._FixedClock(_NOW), rul_repository=rul_repo)

    def test_estimate_normal(self) -> None:
        from nom.application.rul_service import RulEstimateRequest  # noqa: PLC0415

        service = self._make_service()
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=0.3,
            features=(1.0, 2.0, 3.0, 4.0, 5.0),
            baseline=(0.9, 1.8, 2.7, 3.6, 4.5),
        )
        result = service.estimate(request)
        assert result.is_estimated() is True
        assert result.value_hours is not None
        assert result.value_hours > 0
        assert result.uncertainty_method == RulMethod.BOOTSTRAP_CI
        assert result.data_quality == QualityGrade.GOOD

    def test_estimate_no_run_to_failure(self) -> None:
        from nom.application.rul_service import RulEstimateRequest, RulService  # noqa: PLC0415

        class _EmptyRepo:
            def get_latest(self, eq_id: str, limit: int = 10):
                return ()

        service = RulService(clock=self._FixedClock(_NOW), rul_repository=_EmptyRepo())
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=0.3,
            features=(1.0, 2.0, 3.0),
            baseline=(0.9, 1.8, 2.7),
        )
        result = service.estimate(request)
        assert result.is_reliable is False
        assert result.value_hours is None
        assert result.uncertainty_method == RulMethod.NONE

    def test_estimate_invalid_degradation(self) -> None:
        from nom.application.rul_service import RulEstimateRequest  # noqa: PLC0415

        service = self._make_service()
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=1.5,
            features=(1.0, 2.0, 3.0),
            baseline=(0.9, 1.8, 2.7),
        )
        result = service.estimate(request)
        assert result.is_reliable is False
        assert result.value_hours is None

    def test_estimate_zero_degradation(self) -> None:
        from nom.application.rul_service import RulEstimateRequest  # noqa: PLC0415

        service = self._make_service()
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=0.0,
            features=(1.0, 2.0, 3.0, 4.0, 5.0),
            baseline=(1.0, 2.0, 3.0, 4.0, 5.0),
        )
        result = service.estimate(request)
        assert result.is_estimated() is True
        assert result.value_hours is not None
        assert result.value_hours > 0

    def test_estimate_full_degradation(self) -> None:
        from nom.application.rul_service import RulEstimateRequest  # noqa: PLC0415

        service = self._make_service()
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=1.0,
            features=(10.0, 20.0, 30.0),
            baseline=(1.0, 2.0, 3.0),
        )
        result = service.estimate(request)
        assert result.is_reliable is False
        assert result.value_hours is None

    def test_estimate_empty_features(self) -> None:
        from nom.application.rul_service import RulEstimateRequest  # noqa: PLC0415

        service = self._make_service()
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=0.3,
            features=(),
            baseline=(),
        )
        result = service.estimate(request)
        assert result.is_reliable is False

    def test_bootstrap_ci_computed(self) -> None:
        from nom.application.rul_service import RulEstimateRequest  # noqa: PLC0415

        service = self._make_service()
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=0.3,
            features=(1.0, 2.0, 3.0, 4.0, 5.0),
            baseline=(0.9, 1.8, 2.7, 3.6, 4.5),
        )
        result = service.estimate(request)
        assert result.confidence_lower is not None
        assert result.confidence_upper is not None
        assert result.confidence_lower <= result.confidence_upper

    def test_effectiveness_evaluation(self) -> None:
        service = self._make_service()
        predictions = ((100.0, 90.0, 110.0), (200.0, 180.0, 220.0))
        actuals = (100.0, 200.0)
        result = service.evaluate_effectiveness(predictions, actuals)
        assert result.interval_coverage == 1.0
        assert result.mean_absolute_error == 0.0

    def test_effective_and_expires_at(self) -> None:
        from nom.application.rul_service import RulEstimateRequest  # noqa: PLC0415

        service = self._make_service()
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=0.3,
            features=(1.0, 2.0, 3.0),
            baseline=(0.9, 1.8, 2.7),
        )
        result = service.estimate(request)
        assert result.effective_at == _NOW
        assert result.expires_at == _NOW + timedelta(hours=24)


class TestEdgeCases:
    def test_single_feature(self) -> None:
        from nom.application.rul_service import RulEstimateRequest, RulService  # noqa: PLC0415

        service = RulService(clock=TestRulService._FixedClock(_NOW))
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=0.3,
            features=(1.0,),
            baseline=(0.9,),
        )
        result = service.estimate(request)
        assert result.is_estimated() is True

    def test_negative_degradation(self) -> None:
        from nom.application.rul_service import RulEstimateRequest, RulService  # noqa: PLC0415

        service = RulService(clock=TestRulService._FixedClock(_NOW))
        request = RulEstimateRequest(
            equipment_id="eq-001",
            degradation_score=-0.1,
            features=(1.0, 2.0, 3.0),
            baseline=(0.9, 1.8, 2.7),
        )
        result = service.estimate(request)
        assert result.is_reliable is False
