"""特征计算器频域部分单元测试（F-FEAT-01）。

从 ``test_feature_computer.py`` 拆出以满足单文件 ≤400 行红线。
覆盖：边界值、FFT、频谱分析、包络分析、倒谱分析、频域特征聚合。
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest

from nom.adapters.feature_computer import compute_features
from nom.adapters.feature_computer_freq import (
    CepstrumFeatures,
    EnvelopeFeatures,
    FrequencyDomainFeatures,
    SpectrumFeatures,
    analyze_cepstrum,
    analyze_envelope,
    analyze_spectrum,
    compute_cepstrum,
    compute_frequency_features,
    compute_spectrum,
    fft_radix2,
    format_frequency_features,
    hilbert_transform,
    next_power_of_two,
)
from nom.domain.config_schema import DiagnosisConfig
from nom.domain.entities import Sensor
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------


class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)

_CONFIG = DiagnosisConfig(
    confidence=0.8,
    min_valid_sensors=1,
    health_weights=None,
)


def _make_sensor(
    sensor_id: str = "s1",
    **overrides,
) -> Sensor:
    defaults = {
        "equipment_id": "e1",
        "metric": "vibration_rms",
        "unit": "mm/s RMS",
        "range_min": 0.0,
        "range_max": 50.0,
        "sampling_interval_seconds": 60,
    }
    defaults.update(overrides)
    return Sensor(id=sensor_id, **defaults)


def _make_point(
    sensor_id: str = "s1",
    **overrides,
) -> DataPoint:
    defaults = {
        "metric": "vibration_rms",
        "observed_at": _NOW,
        "value": 5.0,
    }
    defaults.update(overrides)
    return DataPoint(sensor_id=sensor_id, **defaults)


def _make_batch(*points: DataPoint) -> TelemetryBatch:
    return TelemetryBatch(
        equipment_id="e1",
        window_start=_NOW,
        window_end=_NOW + timedelta(hours=1),
        points=points,
    )


# ---------------------------------------------------------------------------
# 边界值
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_negative_values(self) -> None:
        points = tuple(_make_point(value=-float(i)) for i in range(10))
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        assert vec.values["vibration_rms_min"] < 0

    def test_extreme_values(self) -> None:
        points = tuple(_make_point(value=1e10) for _ in range(5))
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        assert vec.values["vibration_rms_mean"] > 1e9

    def test_inf_values(self) -> None:
        points = (
            _make_point(value=5.0),
            _make_point(value=float("inf")),
        )
        batch = _make_batch(*points)
        sensor = _make_sensor("s1")
        fs = compute_features(batch, (sensor,), _CONFIG)
        vec = fs.vectors[0]
        # inf 被过滤，只剩 5.0
        assert abs(vec.values["vibration_rms_mean"] - 5.0) < 0.1


# ---------------------------------------------------------------------------
# 频域特征（F-FEAT-01）
# ---------------------------------------------------------------------------


class TestFFT:
    """FFT 测试。"""

    def test_next_power_of_two(self) -> None:
        assert next_power_of_two(1) == 1
        assert next_power_of_two(2) == 2
        assert next_power_of_two(3) == 4
        assert next_power_of_two(5) == 8
        assert next_power_of_two(16) == 16

    def test_fft_radix2_sine(self) -> None:
        """正弦波 FFT。"""
        signal = [math.sin(2 * math.pi * 0.1 * i) for i in range(64)]
        spectrum = fft_radix2(signal)
        assert len(spectrum) == 64
        # 能量集中在正频率，DC 分量应较小
        assert abs(spectrum[0]) < 10.0  # 允许一定 DC 偏移

    def test_compute_spectrum(self) -> None:
        """频谱计算。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(256)]
        freqs, amps = compute_spectrum(signal, 1000.0)
        assert len(freqs) == 128
        assert len(amps) == 128
        assert freqs[0] == 0.0
        # 奈奎斯特频率 = 采样率 / 2 = 500 Hz
        # 由于 FFT 零填充到 256 点，实际频率分辨率为 1000/256 = 3.90625 Hz
        # 最后一个频率点 = 500 - 3.90625 = 496.09375 Hz
        assert abs(freqs[-1] - 500.0) < 5.0  # 允许浮点误差


class TestSpectrumAnalysis:
    """频谱分析测试。"""

    def test_sine_wave_spectrum(self) -> None:
        """正弦波频谱分析。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(256)]
        features = analyze_spectrum(signal, 1000.0)
        assert isinstance(features, SpectrumFeatures)
        # 主频应在 50 Hz 附近
        assert abs(features.peak_frequency - 50.0) < 5.0
        assert features.peak_amplitude > 0.5

    def test_empty_signal(self) -> None:
        """空信号频谱分析。"""
        features = analyze_spectrum([], 1000.0)
        assert features.peak_frequency == 0.0
        assert features.peak_amplitude == 0.0

    def test_spectral_centroid(self) -> None:
        """频谱质心计算。"""
        signal = [math.sin(2 * math.pi * 100 * i / 1000) for i in range(256)]
        features = analyze_spectrum(signal, 1000.0)
        assert features.spectral_centroid > 0.0

    def test_spectral_bandwidth(self) -> None:
        """频谱带宽计算。"""
        signal = [math.sin(2 * math.pi * 100 * i / 1000) for i in range(256)]
        features = analyze_spectrum(signal, 1000.0)
        assert features.spectral_bandwidth > 0.0

    def test_harmonic_ratio(self) -> None:
        """谐波比计算。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(256)]
        features = analyze_spectrum(signal, 1000.0)
        assert 0.0 <= features.harmonic_ratio <= 1.0


class TestEnvelopeAnalysis:
    """包络分析测试。"""

    def test_envelope_transform(self) -> None:
        """Hilbert 变换。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(128)]
        envelope = hilbert_transform(signal)
        assert len(envelope) == len(signal)
        assert all(e >= 0 for e in envelope)

    def test_envelope_analysis(self) -> None:
        """包络分析。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(128)]
        features = analyze_envelope(signal, 1000.0)
        assert isinstance(features, EnvelopeFeatures)
        assert features.envelope_peak > 0.0
        assert features.envelope_rms > 0.0
        assert features.envelope_creest_factor > 0.0

    def test_empty_envelope(self) -> None:
        """空信号包络分析。"""
        features = analyze_envelope([], 1000.0)
        assert features.envelope_peak == 0.0


class TestCepstrumAnalysis:
    """倒谱分析测试。"""

    def test_cepstrum_compute(self) -> None:
        """倒谱计算。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(128)]
        cepstrum = compute_cepstrum(signal)
        assert len(cepstrum) == len(signal)

    def test_cepstrum_analysis(self) -> None:
        """倒谱分析。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(128)]
        features = analyze_cepstrum(signal)
        assert isinstance(features, CepstrumFeatures)
        assert features.cepstrum_peak > 0.0

    def test_empty_cepstrum(self) -> None:
        """空信号倒谱分析。"""
        features = analyze_cepstrum([])
        assert features.cepstrum_peak == 0.0


class TestFrequencyDomainFeatures:
    """频域特征聚合测试。"""

    def test_compute_frequency_features(self) -> None:
        """频域特征计算。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(256)]
        features = compute_frequency_features(signal, 1000.0)
        assert isinstance(features, FrequencyDomainFeatures)
        assert isinstance(features.spectrum, SpectrumFeatures)
        assert isinstance(features.envelope, EnvelopeFeatures)
        assert isinstance(features.cepstrum, CepstrumFeatures)

    def test_format_frequency_features(self) -> None:
        """频域特征格式化。"""
        signal = [math.sin(2 * math.pi * 50 * i / 1000) for i in range(256)]
        features = compute_frequency_features(signal, 1000.0)
        result = format_frequency_features(features, "vibration_rms")
        assert isinstance(result, dict)
        assert "vibration_rms_peak_frequency" in result
        assert "vibration_rms_spectral_centroid" in result
        assert "vibration_rms_envelope_peak" in result
        assert "vibration_rms_cepstrum_peak" in result
        # 所有值应为浮点数
        assert all(isinstance(v, (int, float)) for v in result.values())
