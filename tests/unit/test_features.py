"""特征计算测试（F-FEAT-01、GB/T 46129—2025 6.1.3.2/6.2.4/7.3.2/3）。

覆盖归一化、频域、包络、时域特征与边界场景。
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from nom.adapters.feature_loader import (
    FeatureRulesConfigError,
    load_feature_rules,
)
from nom.domain.normalization import (
    NormalizationConfig,
    NormalizationError,
    NormalizationMethod,
    normalize,
)
from nom.domain.spectral import (
    EnvelopeConfig,
    FeatureError,
    SpectralConfig,
    envelope_analysis,
    spectral_analysis,
    time_domain_features,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 测试数据工厂
# ---------------------------------------------------------------------------


def _sine_wave(
    freq: float = 50.0, n: int = 256, sr: float = 1000.0, noise: float = 0.01
) -> list[float]:
    """生成正弦波。"""
    import random

    rng = random.Random(42)
    return [math.sin(2.0 * math.pi * freq * i / sr) + rng.uniform(-noise, noise) for i in range(n)]


# ---------------------------------------------------------------------------
# NormalizationConfig
# ---------------------------------------------------------------------------


class TestNormalizationConfig:
    def test_min_max_valid(self) -> None:
        config = NormalizationConfig(
            method=NormalizationMethod.MIN_MAX, range_min=0.0, range_max=1.0
        )
        assert config.method == NormalizationMethod.MIN_MAX

    def test_min_max_invalid_range(self) -> None:
        with pytest.raises(ValueError, match="range_min"):
            NormalizationConfig(method=NormalizationMethod.MIN_MAX, range_min=10.0, range_max=0.0)

    def test_zscore_valid(self) -> None:
        config = NormalizationConfig(method=NormalizationMethod.ZSCORE, window_size=100)
        assert config.window_size == 100

    def test_zscore_invalid_window(self) -> None:
        with pytest.raises(ValueError, match="window_size"):
            NormalizationConfig(method=NormalizationMethod.ZSCORE, window_size=5)

    def test_robust_valid(self) -> None:
        config = NormalizationConfig(
            method=NormalizationMethod.ROBUST,
            window_size=100,
            iqr_multiplier=1.5,
        )
        assert config.iqr_multiplier == 1.5


# ---------------------------------------------------------------------------
# normalize
# ---------------------------------------------------------------------------


class TestNormalize:
    def test_min_max_basic(self) -> None:
        data = [0.0, 5.0, 10.0]
        config = NormalizationConfig(
            method=NormalizationMethod.MIN_MAX, range_min=0.0, range_max=1.0
        )
        result = normalize(data, config)
        assert result[0] == pytest.approx(0.0, abs=1e-10)
        assert result[1] == pytest.approx(0.5, abs=1e-10)
        assert result[2] == pytest.approx(1.0, abs=1e-10)

    def test_min_max_custom_range(self) -> None:
        data = [0.0, 5.0, 10.0]
        config = NormalizationConfig(
            method=NormalizationMethod.MIN_MAX, range_min=-1.0, range_max=1.0
        )
        result = normalize(data, config)
        assert result[0] == pytest.approx(-1.0, abs=1e-10)
        assert result[1] == pytest.approx(0.0, abs=1e-10)
        assert result[2] == pytest.approx(1.0, abs=1e-10)

    def test_min_max_flat(self) -> None:
        data = [5.0, 5.0, 5.0]
        config = NormalizationConfig(
            method=NormalizationMethod.MIN_MAX, range_min=0.0, range_max=1.0
        )
        result = normalize(data, config)
        assert all(r == 0.0 for r in result)

    def test_zscore_basic(self) -> None:
        data = [1.0, 2.0, 3.0, 4.0, 5.0]
        config = NormalizationConfig(method=NormalizationMethod.ZSCORE, window_size=10)
        result = normalize(data, config)
        mean = sum(result) / len(result)
        assert mean == pytest.approx(0.0, abs=1e-10)

    def test_zscore_short_data(self) -> None:
        data = [1.0, 2.0, 3.0]
        config = NormalizationConfig(method=NormalizationMethod.ZSCORE, window_size=100)
        result = normalize(data, config)
        assert len(result) == len(data)

    def test_robust_basic(self) -> None:
        data = [1.0, 2.0, 3.0, 4.0, 5.0, 100.0]  # 100 是离群点
        config = NormalizationConfig(
            method=NormalizationMethod.ROBUST, window_size=10, iqr_multiplier=1.5
        )
        result = normalize(data, config)
        assert len(result) == len(data)

    def test_empty_data(self) -> None:
        config = NormalizationConfig(method=NormalizationMethod.MIN_MAX)
        with pytest.raises(NormalizationError, match="不能为空"):
            normalize([], config)


# ---------------------------------------------------------------------------
# SpectralConfig
# ---------------------------------------------------------------------------


class TestSpectralConfig:
    def test_valid(self) -> None:
        config = SpectralConfig()
        assert config.fft_length == 1024
        assert config.window == "hann"

    def test_unknown_window(self) -> None:
        with pytest.raises(ValueError, match="未知窗函数"):
            SpectralConfig(window="unknown")


# ---------------------------------------------------------------------------
# spectral_analysis
# ---------------------------------------------------------------------------


class TestSpectralAnalysis:
    def test_sine_peak(self) -> None:
        data = _sine_wave(freq=50.0, n=1024, sr=1000.0)
        config = SpectralConfig(fft_length=1024, sampling_rate=1000.0)
        feature = spectral_analysis(data, config)
        # 峰值频率应在 50 Hz 附近（分辨率 ~1 Hz）
        assert 45.0 <= feature.freq_peak_hz <= 55.0
        assert feature.peak_amplitude > 0
        assert feature.fft_length == 1024
        assert feature.sampling_rate == 1000.0

    def test_band_energy(self) -> None:
        data = _sine_wave(freq=50.0, n=1024, sr=1000.0)
        config = SpectralConfig(
            fft_length=1024,
            sampling_rate=1000.0,
            band_low=(0.0, 100.0),
            band_mid=(100.0, 500.0),
            band_high=(500.0, 1000.0),
        )
        feature = spectral_analysis(data, config)
        # 50 Hz 信号应集中在低频带
        assert feature.band_energy_low > feature.band_energy_mid
        assert feature.band_energy_low > feature.band_energy_high
        assert feature.total_energy > 0

    def test_empty_data(self) -> None:
        config = SpectralConfig()
        with pytest.raises(FeatureError, match="不能为空"):
            spectral_analysis([], config)

    def test_spectral_centroid(self) -> None:
        data = _sine_wave(freq=100.0, n=512, sr=1000.0)
        config = SpectralConfig(fft_length=512, sampling_rate=1000.0)
        feature = spectral_analysis(data, config)
        # 谱质心应在 100 Hz 附近
        assert 50.0 <= feature.spectral_centroid <= 200.0


# ---------------------------------------------------------------------------
# envelope_analysis
# ---------------------------------------------------------------------------


class TestEnvelopeAnalysis:
    def test_basic(self) -> None:
        data = _sine_wave(freq=50.0, n=1024, sr=1000.0)
        config = EnvelopeConfig()
        feature = envelope_analysis(data, config)
        assert isinstance(feature.envelope_kurtosis, float)
        assert isinstance(feature.envelope_skewness, float)
        assert feature.envelope_crest_factor > 0

    def test_empty_data(self) -> None:
        config = EnvelopeConfig()
        with pytest.raises(FeatureError, match="不能为空"):
            envelope_analysis([], config)


# ---------------------------------------------------------------------------
# time_domain_features
# ---------------------------------------------------------------------------


class TestTimeDomainFeatures:
    def test_sine_wave(self) -> None:
        data = _sine_wave(freq=50.0, n=256, sr=1000.0, noise=0.0)
        feature = time_domain_features(data)
        # 正弦波 RMS ≈ 1/√2
        assert feature.rms == pytest.approx(1.0 / math.sqrt(2), rel=0.1)
        assert feature.peak == pytest.approx(1.0, abs=0.02)
        assert feature.peak_to_peak == pytest.approx(2.0, abs=0.02)
        assert feature.crest_factor == pytest.approx(feature.peak / feature.rms, rel=0.1)

    def test_constant_signal(self) -> None:
        data = [5.0] * 100
        feature = time_domain_features(data)
        assert feature.rms == pytest.approx(0.0, abs=1e-10)
        assert feature.peak == pytest.approx(0.0, abs=1e-10)

    def test_empty_data(self) -> None:
        with pytest.raises(FeatureError, match="不能为空"):
            time_domain_features([])


# ---------------------------------------------------------------------------
# load_feature_rules
# ---------------------------------------------------------------------------


class TestLoadFeatureRules:
    def test_load_real_config(self) -> None:
        path = Path(__file__).resolve().parents[2] / "config" / "rules" / "feature.yaml"
        rules = load_feature_rules(path)
        assert rules.version == "1.0.0"
        assert len(rules.normalization) >= 1
        assert len(rules.spectral) >= 1
        assert len(rules.envelope) >= 1

    def test_load_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(FeatureRulesConfigError, match="不存在"):
            load_feature_rules(tmp_path / "missing.yaml")

    def test_load_unknown_key(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text(
            "features:\n  version: '1.0.0'\n  unexpected: true\n",
            encoding="utf-8",
        )
        with pytest.raises(FeatureRulesConfigError, match="未知键"):
            load_feature_rules(path)

    def test_load_invalid_method(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text(
            "features:\n"
            "  version: '1.0.0'\n"
            "  normalization:\n"
            "    - metric: x\n"
            "      method: invalid\n",
            encoding="utf-8",
        )
        with pytest.raises(FeatureRulesConfigError, match="非法"):
            load_feature_rules(path)

    def test_duplicate_metric(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text(
            "features:\n"
            "  version: '1.0.0'\n"
            "  normalization:\n"
            "    - metric: x\n"
            "      method: zscore\n"
            "      window_size: 100\n"
            "    - metric: x\n"
            "      method: min_max\n"
            "      range_min: 0.0\n"
            "      range_max: 1.0\n",
            encoding="utf-8",
        )
        with pytest.raises(FeatureRulesConfigError, match="重复 metric"):
            load_feature_rules(path)

    def test_empty_version(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text(
            "features:\n  version: ''\n  normalization: []\n  spectral: []\n  envelope: []\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="版本号|必须是非空字符串"):
            load_feature_rules(path)
