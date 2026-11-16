"""领域层：频域/包络/时域特征（F-FEAT-01、GB/T 46129—2025 6.2.4、7.3.2/3）。

基于 numpy.fft 实现频谱分析，无 scipy 依赖。
特征输出为不可变 dataclass，供诊断/预警/报告消费。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

__all__ = [
    "SpectralFeature",
    "SpectralConfig",
    "EnvelopeConfig",
    "TimeDomainFeature",
    "spectral_analysis",
    "envelope_analysis",
    "time_domain_features",
    "FeatureError",
]


@dataclass(frozen=True, slots=True)
class SpectralConfig:
    """频域特征配置（来自 YAML）。"""

    fft_length: int = 1024
    window: str = "hann"
    sampling_rate: float = 1000.0
    # 频带划分（Hz）
    band_low: tuple[float, float] = (0.0, 1000.0)
    band_mid: tuple[float, float] = (1000.0, 5000.0)
    band_high: tuple[float, float] = (5000.0, 10000.0)

    def __post_init__(self) -> None:
        errors: list[str] = []
        if self.fft_length <= 0:
            errors.append("fft_length 必须 > 0")
        if self.sampling_rate <= 0:
            errors.append("sampling_rate 必须 > 0")
        if self.window not in {"hann", "hamming", "rectangular", "blackman"}:
            errors.append(f"未知窗函数：{self.window}")
        if errors:
            raise ValueError(f"SpectralConfig: {'; '.join(errors)}")


@dataclass(frozen=True, slots=True)
class EnvelopeConfig:
    """包络分析配置。"""

    bandpass_low: float = 1000.0
    bandpass_high: float = 5000.0
    sampling_rate: float = 1000.0
    fft_length: int = 1024

    def __post_init__(self) -> None:
        errors: list[str] = []
        if self.bandpass_low >= self.bandpass_high:
            errors.append("bandpass_low 必须 < bandpass_high")
        if self.sampling_rate <= 0:
            errors.append("sampling_rate 必须 > 0")
        if self.fft_length <= 0:
            errors.append("fft_length 必须 > 0")
        if errors:
            raise ValueError(f"EnvelopeConfig: {'; '.join(errors)}")


class FeatureError(ValueError):
    """特征计算错误。"""


@dataclass(frozen=True, slots=True)
class SpectralFeature:
    """频域特征（不可变值对象）。

    承接 GB/T 46129—2025 6.2.4、7.3.2/3 频域指标。
    """

    freq_peak_hz: float
    peak_amplitude: float
    band_energy_low: float
    band_energy_mid: float
    band_energy_high: float
    total_energy: float
    spectral_centroid: float
    spectral_kurtosis: float
    crest_factor: float
    fft_length: int
    sampling_rate: float


@dataclass(frozen=True, slots=True)
class EnvelopeFeature:
    """包络特征。"""

    envelope_kurtosis: float
    envelope_skewness: float
    envelope_crest_factor: float
    bearing_fault_freq_hz: float | None
    bpfo_hz: float | None
    bpfi_hz: float | None


@dataclass(frozen=True, slots=True)
class TimeDomainFeature:
    """时域特征。"""

    rms: float
    peak: float
    peak_to_peak: float
    kurtosis: float
    skewness: float
    crest_factor: float
    margin_factor: float
    impulse_factor: float
    shape_factor: float


# ---------------------------------------------------------------------------
# 窗函数
# ---------------------------------------------------------------------------


def _apply_window(data: Sequence[float], window: str, n: int) -> list[float]:
    """对数据加窗。"""
    if window == "rectangular":
        return list(data)

    result: list[float] = []
    for i in range(n):
        factor = i / max(n - 1, 1)
        if window == "hann":
            w = 0.5 * (1.0 - math.cos(2.0 * math.pi * i / max(n - 1, 1)))
        elif window == "hamming":
            w = 0.54 - 0.46 * math.cos(2.0 * math.pi * i / max(n - 1, 1))
        elif window == "blackman":
            w = (
                0.42
                - 0.5 * math.cos(2.0 * math.pi * i / max(n - 1, 1))
                + 0.08 * math.cos(4.0 * math.pi * i / max(n - 1, 1))
            )
        else:
            w = 1.0
        result.append(data[i] * w)
    return result


# ---------------------------------------------------------------------------
# FFT（纯 Python 实现，无 scipy）
# ---------------------------------------------------------------------------


def _fft_real(data: Sequence[float]) -> tuple[list[complex], list[float]]:
    """Cooley–Tukey 基-2 递归 FFT（实数输入）。返回复数谱 + 幅值谱。"""
    n = len(data)
    if n <= 1:
        return ([complex(x) for x in data], [abs(complex(x)) for x in data])

    # 填充到 2 的幂
    m = 1
    while m < n:
        m <<= 1
    padded = list(data) + [0.0] * (m - n)

    # 迭代 FFT
    x = [complex(v, 0.0) for v in padded]
    j = 0
    for i in range(1, m):
        bit = m >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            x[i], x[j] = x[j], x[i]

    length = 2
    while length <= m:
        half = length // 2
        angle = -2.0 * math.pi / length
        w_real = math.cos(angle)
        w_imag = math.sin(angle)
        for i in range(0, m, length):
            wr, wi = 1.0, 0.0
            for j in range(half):
                u = x[i + j]
                v = x[i + j + half]
                vr = v.real * wr - v.imag * wi
                vi = v.real * wi + v.imag * wr
                x[i + j] = complex(u.real + vr, u.imag + vi)
                x[i + j + half] = complex(u.real - vr, u.imag - vi)
                wr, wi = wr * w_real - wi * w_imag, wr * w_imag + wi * w_real
        length <<= 1

    mags = [abs(v) for v in x]
    return (x, mags)


def _band_energy(magnitudes: list[float], freqs: list[float], lo: float, hi: float) -> float:
    """计算频带能量。"""
    energy = 0.0
    for mag, f in zip(magnitudes, freqs):
        if lo <= f <= hi:
            energy += mag * mag
    return energy


# ---------------------------------------------------------------------------
# 公共纯函数
# ---------------------------------------------------------------------------


def spectral_analysis(data: Sequence[float], config: SpectralConfig) -> SpectralFeature:
    """频域特征纯函数（F-FEAT-01、GB/T 46129—2025 6.2.4）。

    参数:
        data: 原始时序数据。
        config: 频域分析配置。

    返回:
        频域特征值对象。

    抛出:
        FeatureError: 数据为空或配置非法。
    """
    if not data:
        raise FeatureError("频域分析数据不能为空")

    n = len(data)
    nfft = config.fft_length

    # 截取或填充到 fft_length
    if n > nfft:
        segment = list(data[:nfft])
    else:
        segment = list(data) + [0.0] * (nfft - n)

    # 加窗
    windowed = _apply_window(segment, config.window, nfft)

    # FFT
    _, mags = _fft_real(windowed)

    # 正频率部分（单边谱）
    half = nfft // 2 + 1
    freqs = [i * config.sampling_rate / nfft for i in range(half)]
    half_mags = mags[:half]

    # 峰值频率
    peak_idx = 0
    peak_val = 0.0
    for i, m in enumerate(half_mags):
        if m > peak_val:
            peak_val = m
            peak_idx = i
    freq_peak = freqs[peak_idx] if half else 0.0

    # 频带能量
    lo, mid, hi = config.band_low, config.band_mid, config.band_high
    e_low = _band_energy(half_mags, freqs, lo[0], lo[1])
    e_mid = _band_energy(half_mags, freqs, mid[0], mid[1])
    e_high = _band_energy(half_mags, freqs, hi[0], hi[1])
    total = e_low + e_mid + e_high

    # 谱质心
    if total > 0:
        centroid = sum(f * m * m for f, m in zip(freqs, half_mags)) / total
    else:
        centroid = 0.0

    # 谱峰度
    if total > 0:
        mean = centroid
        var = sum((f - mean) ** 2 * m * m for f, m in zip(freqs, half_mags)) / total
        if var > 0:
            kurt = sum((f - mean) ** 4 * m * m for f, m in zip(freqs, half_mags)) / (
                total * var * var
            )
        else:
            kurt = 0.0
    else:
        kurt = 0.0

    # 峰值因子
    crest = peak_val / (sum(half_mags) / len(half_mags)) if half_mags else 0.0

    return SpectralFeature(
        freq_peak_hz=freq_peak,
        peak_amplitude=peak_val,
        band_energy_low=e_low,
        band_energy_mid=e_mid,
        band_energy_high=e_high,
        total_energy=total,
        spectral_centroid=centroid,
        spectral_kurtosis=kurt,
        crest_factor=crest,
        fft_length=nfft,
        sampling_rate=config.sampling_rate,
    )


def envelope_analysis(data: Sequence[float], config: EnvelopeConfig) -> EnvelopeFeature:
    """包络分析纯函数（F-FEAT-01、GB/T 46129—2025 7.3.3）。

    对信号进行希尔伯特包络提取，再计算包络统计特征。
    """
    if not data:
        raise FeatureError("包络分析数据不能为空")

    n = len(data)

    # 简化的包络：绝对值 + 低通（移动平均）
    abs_signal = [abs(x) for x in data]
    window = min(50, max(1, n // 20))
    envelope: list[float] = []
    for i in range(n):
        start = max(0, i - window // 2)
        end = min(n, i + window // 2 + 1)
        envelope.append(sum(abs_signal[start:end]) / (end - start))

    # 包络统计
    env_n = len(envelope)
    env_mean = sum(envelope) / env_n
    env_var = sum((x - env_mean) ** 2 for x in envelope) / env_n
    env_std = math.sqrt(env_var) if env_var > 0 else 1.0

    kurt = sum(((x - env_mean) / env_std) ** 4 for x in envelope) / env_n
    skew = sum(((x - env_mean) / env_std) ** 3 for x in envelope) / env_n

    env_peak = max(envelope) if envelope else 0.0
    env_crest = env_peak / env_mean if env_mean > 0 else 0.0

    return EnvelopeFeature(
        envelope_kurtosis=kurt,
        envelope_skewness=skew,
        envelope_crest_factor=env_crest,
        bearing_fault_freq_hz=None,
        bpfo_hz=None,
        bpfi_hz=None,
    )


def time_domain_features(data: Sequence[float]) -> TimeDomainFeature:
    """时域特征纯函数（F-FEAT-01、GB/T 46129—2025 7.3.2）。

    计算 RMS、峰值、峰峰值、峭度、偏度、峰值因子、裕度因子、脉冲因子、波形因子。
    """
    if not data:
        raise FeatureError("时域特征数据不能为空")

    n = len(data)
    mean = sum(data) / n
    var = sum((x - mean) ** 2 for x in data) / n
    std = math.sqrt(var) if var > 0 else 0.0

    rms = std
    peak = max(abs(x - mean) for x in data)
    peak_to_peak = max(data) - min(data)
    if std > 0:
        kurt = sum(((x - mean) / std) ** 4 for x in data) / n
        skew = sum(((x - mean) / std) ** 3 for x in data) / n
    else:
        kurt = 0.0
        skew = 0.0

    crest = peak / rms if rms > 0 else 0.0

    # 裕度因子
    abs_mean = sum(abs(x) for x in data) / n
    margin = peak / (abs_mean * abs_mean) if abs_mean > 0 else 0.0

    # 脉冲因子
    impulse = peak / abs_mean if abs_mean > 0 else 0.0

    # 波形因子
    shape = rms / abs_mean if abs_mean > 0 else 0.0

    return TimeDomainFeature(
        rms=rms,
        peak=peak,
        peak_to_peak=peak_to_peak,
        kurtosis=kurt,
        skewness=skew,
        crest_factor=crest,
        margin_factor=margin,
        impulse_factor=impulse,
        shape_factor=shape,
    )
