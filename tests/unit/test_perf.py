"""性能基准与容量实测单元测试（F-SYS-13、GB/T 46129—2025 7.4.2.7/9.1.3）。

覆盖：PerformanceBaseline/PerformanceStatus/PerfService/阈值冻结/边界场景。
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nom.application.perf_service import PerfService, ThresholdConfig
from nom.domain.performance import PerformanceBaseline, PerformanceStatus

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)


class _FixedClock:
    """固定时钟用于测试。"""

    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


class TestPerformanceStatus:
    """测试 PerformanceStatus 枚举。"""

    def test_enum_values(self) -> None:
        assert PerformanceStatus.MEASURED.value == "measured"
        assert PerformanceStatus.PENDING_THRESHOLD.value == "pending_threshold"
        assert PerformanceStatus.FROZEN.value == "frozen"
        assert PerformanceStatus.EXCEEDED.value == "exceeded"


class TestPerformanceBaseline:
    """测试 PerformanceBaseline 值对象。"""

    def _make_baseline(
        self,
        status: PerformanceStatus = PerformanceStatus.MEASURED,
        threshold_warning: float | None = 100.0,
        threshold_critical: float | None = 200.0,
    ) -> PerformanceBaseline:
        return PerformanceBaseline(
            metric="test_metric",
            baseline_value=50.0,
            unit="ms",
            threshold_warning=threshold_warning,
            threshold_critical=threshold_critical,
            measured_at=_NOW,
            status=status,
        )

    def test_construction(self) -> None:
        b = self._make_baseline()
        assert b.metric == "test_metric"
        assert b.baseline_value == 50.0
        assert b.unit == "ms"
        assert b.threshold_warning == 100.0
        assert b.threshold_critical == 200.0
        assert b.status == PerformanceStatus.MEASURED

    def test_is_threshold_defined(self) -> None:
        b = self._make_baseline()
        assert b.is_threshold_defined() is True

        b2 = self._make_baseline(threshold_warning=None)
        assert b2.is_threshold_defined() is False

    def test_check_exceeded(self) -> None:
        b = self._make_baseline()
        assert b.check_exceeded(250.0) is True
        assert b.check_exceeded(150.0) is False
        assert b.check_exceeded(50.0) is False

    def test_check_exceeded_no_threshold(self) -> None:
        b = self._make_baseline(threshold_critical=None)
        assert b.check_exceeded(1000.0) is False

    def test_check_warning(self) -> None:
        b = self._make_baseline()
        assert b.check_warning(150.0) is True
        assert b.check_warning(50.0) is False

    def test_check_warning_no_threshold(self) -> None:
        b = self._make_baseline(threshold_warning=None)
        assert b.check_warning(1000.0) is False

    def test_frozen(self) -> None:
        b = self._make_baseline()
        with pytest.raises((AttributeError, TypeError)):
            b.baseline_value = 100.0  # type: ignore[misc]


class TestPerfService:
    """测试 PerfService 应用服务。"""

    def _make_service(
        self,
        thresholds: ThresholdConfig | None = None,
    ) -> PerfService:
        return PerfService(clock=_FixedClock(_NOW), thresholds=thresholds)

    def test_measure_stage(self) -> None:
        service = self._make_service()
        # 使用固定的进程启动时间
        process_started = 1000.0
        result = service.measure_stage(process_started)

        assert result.metric == "stage_ms"
        assert result.value > 0
        assert result.unit == "ms"
        assert result.samples == 1

        baseline = service.get_baseline("stage_ms")
        assert baseline is not None
        assert baseline.status == PerformanceStatus.PENDING_THRESHOLD

    def test_measure_api(self) -> None:
        service = self._make_service()
        result = service.measure_api(samples=50)

        assert result.metric == "api_p99_ms"
        assert result.value >= 0
        assert result.unit == "ms"
        assert result.samples == 50

        baseline = service.get_baseline("api_p99_ms")
        assert baseline is not None
        assert baseline.status == PerformanceStatus.PENDING_THRESHOLD

    def test_measure_db(self) -> None:
        service = self._make_service()
        result = service.measure_db(samples=100, batch_size=10)

        assert result.metric == "db_write_tps"
        assert result.value > 0
        assert result.unit == "tps"
        assert result.samples == 100

        baseline = service.get_baseline("db_write_tps")
        assert baseline is not None
        assert baseline.status == PerformanceStatus.PENDING_THRESHOLD

    def test_measure_api_with_provided_latencies(self) -> None:
        service = self._make_service()
        latencies = [10.0, 20.0, 30.0, 40.0, 50.0] * 20  # 100 个样本
        result = service.measure_api(samples=100, measured_latency_ms=latencies)

        assert result.metric == "api_p99_ms"
        # P99 应该是第 99 个百分位
        assert result.value >= 49.0

    def test_measure_db_small_samples(self) -> None:
        service = self._make_service()
        result = service.measure_db(samples=1, batch_size=1)

        assert result.metric == "db_write_tps"
        assert result.value > 0
        assert result.samples == 1

    def test_get_baseline_all(self) -> None:
        service = self._make_service()
        service.measure_stage(0.0)
        service.measure_api(samples=10)

        all_baselines = service.get_baseline()
        assert all_baselines is not None
        assert len(all_baselines) == 2
        assert "stage_ms" in all_baselines
        assert "api_p99_ms" in all_baselines

    def test_get_baseline_single(self) -> None:
        service = self._make_service()
        service.measure_stage(0.0)

        baseline = service.get_baseline("stage_ms")
        assert baseline is not None
        assert baseline.metric == "stage_ms"

        missing = service.get_baseline("nonexistent")
        assert missing is None

    def test_thresholds_frozen_false(self) -> None:
        service = self._make_service()
        assert service.thresholds_frozen is False

    def test_thresholds_frozen_true(self) -> None:
        thresholds = ThresholdConfig(
            stage_ms_warning=500.0,
            stage_ms_critical=1000.0,
            api_p99_ms_warning=200.0,
            api_p99_ms_critical=500.0,
            db_write_tps_warning=5000.0,
            db_write_tps_critical=2000.0,
        )
        service = PerfService(clock=_FixedClock(_NOW), thresholds=thresholds)
        assert service.thresholds_frozen is True


class TestFreezeThresholds:
    """测试阈值冻结功能。"""

    def test_freeze_thresholds(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        service.measure_stage(0.0)
        service.measure_api(samples=10)

        baselines = service.freeze_thresholds(
            stage_ms_warning=500.0,
            stage_ms_critical=1000.0,
            api_p99_ms_warning=200.0,
            api_p99_ms_critical=500.0,
            db_write_tps_warning=5000.0,
            db_write_tps_critical=2000.0,
        )

        assert service.thresholds_frozen is True
        assert len(baselines) == 2

        stage_baseline = service.get_baseline("stage_ms")
        assert stage_baseline is not None
        assert stage_baseline.status == PerformanceStatus.FROZEN
        assert stage_baseline.threshold_warning == 500.0

    def test_freeze_thresholds_updates_existing(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        service.measure_stage(0.0)

        # 冻结前状态
        baseline_before = service.get_baseline("stage_ms")
        assert baseline_before is not None
        assert baseline_before.status == PerformanceStatus.PENDING_THRESHOLD

        # 冻结
        service.freeze_thresholds(
            stage_ms_warning=500.0,
            stage_ms_critical=1000.0,
            api_p99_ms_warning=200.0,
            api_p99_ms_critical=500.0,
            db_write_tps_warning=5000.0,
            db_write_tps_critical=2000.0,
        )

        # 冻结后状态
        baseline_after = service.get_baseline("stage_ms")
        assert baseline_after is not None
        assert baseline_after.status == PerformanceStatus.FROZEN

    def test_freeze_thresholds_no_baselines(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        # 没有测量任何基准

        baselines = service.freeze_thresholds(
            stage_ms_warning=500.0,
            stage_ms_critical=1000.0,
            api_p99_ms_warning=200.0,
            api_p99_ms_critical=500.0,
            db_write_tps_warning=5000.0,
            db_write_tps_critical=2000.0,
        )

        assert service.thresholds_frozen is True
        assert len(baselines) == 0


class TestCheckAll:
    """测试 check_all 批量检查。"""

    def test_check_all_within_thresholds(self) -> None:
        thresholds = ThresholdConfig(
            stage_ms_warning=500.0,
            stage_ms_critical=1000.0,
            api_p99_ms_warning=200.0,
            api_p99_ms_critical=500.0,
            db_write_tps_warning=5000.0,
            db_write_tps_critical=2000.0,
        )
        service = PerfService(clock=_FixedClock(_NOW), thresholds=thresholds)
        service.measure_stage(0.0)

        results = service.check_all({"stage_ms": 300.0})
        assert results["stage_ms"] == PerformanceStatus.FROZEN

    def test_check_all_exceeded(self) -> None:
        thresholds = ThresholdConfig(
            stage_ms_warning=500.0,
            stage_ms_critical=1000.0,
            api_p99_ms_warning=200.0,
            api_p99_ms_critical=500.0,
            db_write_tps_warning=5000.0,
            db_write_tps_critical=2000.0,
        )
        service = PerfService(clock=_FixedClock(_NOW), thresholds=thresholds)
        service.measure_stage(0.0)

        results = service.check_all({"stage_ms": 1200.0})
        assert results["stage_ms"] == PerformanceStatus.EXCEEDED

    def test_check_all_no_baseline(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        results = service.check_all({"unknown_metric": 100.0})
        assert len(results) == 0


class TestEdgeCases:
    """边界场景测试。"""

    def test_measure_api_zero_samples(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        result = service.measure_api(samples=0)

        assert result.metric == "api_p99_ms"
        assert result.samples == 0

    def test_measure_db_zero_samples(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        result = service.measure_db(samples=0, batch_size=1)

        assert result.metric == "db_write_tps"
        assert result.samples == 0

    def test_measure_db_batch_size_larger_than_samples(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        # batch_size > samples 时应该正常工作
        result = service.measure_db(samples=10, batch_size=100)

        assert result.metric == "db_write_tps"
        assert result.samples == 10

    def test_check_exceeded_with_none_threshold(self) -> None:
        baseline = PerformanceBaseline(
            metric="test",
            baseline_value=100.0,
            unit="ms",
            threshold_warning=None,
            threshold_critical=None,
            measured_at=_NOW,
            status=PerformanceStatus.PENDING_THRESHOLD,
        )
        assert baseline.check_exceeded(10000.0) is False
        assert baseline.check_warning(10000.0) is False

    def test_measure_api_large_samples(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        result = service.measure_api(samples=10000)

        assert result.samples == 10000
        assert result.value >= 0

    def test_measure_db_large_samples(self) -> None:
        service = PerfService(clock=_FixedClock(_NOW))
        result = service.measure_db(samples=10000, batch_size=1000)

        assert result.samples == 10000
        assert result.value > 0


class TestThresholdConfig:
    """测试 ThresholdConfig 值对象。"""

    def test_construction(self) -> None:
        config = ThresholdConfig(
            stage_ms_warning=500.0,
            stage_ms_critical=1000.0,
            api_p99_ms_warning=200.0,
            api_p99_ms_critical=500.0,
            db_write_tps_warning=5000.0,
            db_write_tps_critical=2000.0,
        )
        assert config.stage_ms_warning == 500.0
        assert config.api_p99_ms_critical == 500.0
        assert config.db_write_tps_warning == 5000.0
