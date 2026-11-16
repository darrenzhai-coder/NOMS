"""频域特征计算器适配器（F-FEAT-01、C-DATA-02）。

实现频域特征：FFT、频谱分析、包络分析、倒谱分析。纯 Python 实现。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# 频域特征结果
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SpectrumFeatures:
    """频谱特征结果。"""

    peak_frequency: float
    peak_amplitude: float
    spectral_centroid: float
    spectral_bandwidth: float
    spectral_rolloff: float
    spectral_kurtosis: float
    spectral_skewness: float
    harmonic_ratio: float


@dataclass(frozen=True, slots=True)
class EnvelopeFeatures:
    """包络特征结果。"""

    envelope_peak: float
    envelope_rms: float
    envelope_creest_factor: float
    envelope_clearance_factor: float


@dataclass(frozen=True, slots=True)
class CepstrumFeatures:
    """倒谱特征结果。"""

    cepstrum_peak: float
    cepstrum_rms: float
    cepstrum_first_quefrency: float
    cepstrum_harmonic_ratio: float


# ---------------------------------------------------------------------------
# FFT
# ---------------------------------------------------------------------------


def fft_radix2(real: list[float]) -> list[complex]:
    """Radix-2 FFT（纯 Python 实现）。"""
    n = len(real)
    if n < 1 or (n & (n - 1)) != 0:
        raise ValueError(f"FFT 输入长度必须为 2 的幂，当前: {n}")
    j = 0
    spectrum = [complex(x) for x in real]
    for i in range(n):
        if j < i:
            spectrum[i], spectrum[j] = spectrum[j], spectrum[i]
        m = n >> 1
        while m >= 1 and j >= m:
            j -= m
            m >>= 1
        j += m
    step = 2
    while step <= n:
        half = step >> 1
        angle = -2.0 * math.pi / step
        w_real = math.cos(angle)
        w_imag = math.sin(angle)
        for i in range(0, n, step):
            w = complex(1.0, 0.0)
            for j in range(half):
                u = spectrum[i + j]
                v = w * spectrum[i + j + half]
                spectrum[i + j] = u + v
                spectrum[i + j + half] = u - v
                w = complex(w_real * w.real - w_imag * w.imag, w_real * w.imag + w_imag * w.real)
        step <<= 1
    return spectrum


def next_power_of_two(n: int) -> int:
    """返回大于等于 n 的最小 2 的幂。"""
    return 1 if n <= 0 else 1 << (n - 1).bit_length()


def compute_spectrum(
    signal: list[float],
    sampling_rate: float,
) -> tuple[list[float], list[float]]:
    """计算信号频谱。"""
    if not signal:
        return ([], [])
    n = len(signal)
    fft_size = next_power_of_two(n)
    padded = signal + [0.0] * (fft_size - n)
    spectrum = fft_radix2(padded)
    half = fft_size // 2
    freqs = [i * sampling_rate / fft_size for i in range(half)]
    amps = [abs(spectrum[i]) * 2.0 / fft_size for i in range(half)]
    return (freqs, amps)


# ---------------------------------------------------------------------------
# 频谱分析
# ---------------------------------------------------------------------------


def analyze_spectrum(signal: list[float], sampling_rate: float) -> SpectrumFeatures:
    """频谱分析。"""
    freqs, amps = compute_spectrum(signal, sampling_rate)
    if not freqs:
        return SpectrumFeatures(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    peak_idx = max(range(len(amps)), key=lambda i: amps[i])
    peak_freq, peak_amp = freqs[peak_idx], amps[peak_idx]
    total_energy = sum(amps)
    centroid = (
        sum(f * a for f, a in zip(freqs, amps, strict=True)) / total_energy
        if total_energy > 0
        else 0.0
    )
    variance = (
        sum(a * (f - centroid) ** 2 for f, a in zip(freqs, amps, strict=True)) / total_energy
        if total_energy > 0
        else 0.0
    )
    bandwidth = math.sqrt(variance)
    energy_cumsum = 0.0
    target_energy = 0.85 * total_energy
    rolloff = freqs[-1]
    for f, a in zip(freqs, amps, strict=True):
        energy_cumsum += a
        if energy_cumsum >= target_energy:
            rolloff = f
            break
    if total_energy > 0:
        mean_amp = total_energy / len(amps)
        m4 = sum((a - mean_amp) ** 4 for a in amps) / len(amps)
        m3 = sum((a - mean_amp) ** 3 for a in amps) / len(amps)
        m2 = sum((a - mean_amp) ** 2 for a in amps) / len(amps)
        kurtosis = m4 / (m2**2) - 3.0 if m2 > 0 else 0.0
        skewness = m3 / (m2**1.5) if m2 > 0 else 0.0
    else:
        kurtosis = skewness = 0.0
    sorted_amps = sorted(amps, reverse=True)
    top5_energy = sum(sorted_amps[:5])
    harmonic_ratio = top5_energy / total_energy if total_energy > 0 else 0.0
    return SpectrumFeatures(
        peak_freq, peak_amp, centroid, bandwidth, rolloff, kurtosis, skewness, harmonic_ratio
    )


# ---------------------------------------------------------------------------
# 包络分析
# ---------------------------------------------------------------------------


def hilbert_transform(signal: list[float]) -> list[float]:
    """Hilbert 变换（近似实现）。"""
    if not signal:
        return []
    n = len(signal)
    fft_size = next_power_of_two(n)
    padded = signal + [0.0] * (fft_size - n)
    spectrum = fft_radix2(padded)
    analytic = [0.0] * fft_size
    half = fft_size // 2
    analytic[0] = spectrum[0].real
    for i in range(1, half):
        analytic[i] = 2.0 * spectrum[i].real
    if fft_size % 2 == 0:
        analytic[half] = spectrum[half].real
    return [abs(x) for x in analytic[:n]]


def analyze_envelope(signal: list[float], sampling_rate: float) -> EnvelopeFeatures:
    """包络分析。"""
    envelope = hilbert_transform(signal)
    if not envelope:
        return EnvelopeFeatures(0.0, 0.0, 0.0, 0.0)
    peak = max(envelope)
    rms = math.sqrt(sum(x**2 for x in envelope) / len(envelope))
    creest_factor = peak / rms if rms > 0 else 0.0
    clearance_factor = peak / (rms**2) if rms > 0 else 0.0
    return EnvelopeFeatures(peak, rms, creest_factor, clearance_factor)


# ---------------------------------------------------------------------------
# 倒谱分析
# ---------------------------------------------------------------------------


def compute_cepstrum(signal: list[float]) -> list[float]:
    """计算倒谱。"""
    if not signal:
        return []
    n = len(signal)
    fft_size = next_power_of_two(n)
    padded = signal + [0.0] * (fft_size - n)
    spectrum = fft_radix2(padded)
    log_amps = [math.log(max(abs(x), 1e-10)) for x in spectrum]
    return [x.real for x in fft_radix2(log_amps)][:n]


def analyze_cepstrum(signal: list[float]) -> CepstrumFeatures:
    """倒谱分析。"""
    cepstrum = compute_cepstrum(signal)
    if not cepstrum:
        return CepstrumFeatures(0.0, 0.0, 0.0, 0.0)
    peak = max(cepstrum)
    rms = math.sqrt(sum(x**2 for x in cepstrum) / len(cepstrum))
    sorted_cep = sorted(cepstrum, reverse=True)
    first_quefrency = float(cepstrum.index(sorted_cep[1])) if len(sorted_cep) > 1 else 0.0
    top5_energy = sum(sorted(x**2 for x in cepstrum)[-5:])
    total_energy = sum(x**2 for x in cepstrum)
    harmonic_ratio = top5_energy / total_energy if total_energy > 0 else 0.0
    return CepstrumFeatures(peak, rms, first_quefrency, harmonic_ratio)


# ---------------------------------------------------------------------------
# 频域特征计算入口
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FrequencyDomainFeatures:
    """频域特征聚合。"""

    spectrum: SpectrumFeatures
    envelope: EnvelopeFeatures
    cepstrum: CepstrumFeatures


def compute_frequency_features(
    signal: list[float],
    sampling_rate: float,
) -> FrequencyDomainFeatures:
    """计算频域特征。"""
    return FrequencyDomainFeatures(
        spectrum=analyze_spectrum(signal, sampling_rate),
        envelope=analyze_envelope(signal, sampling_rate),
        cepstrum=analyze_cepstrum(signal),
    )


def format_frequency_features(
    features: FrequencyDomainFeatures,
    metric: str,
) -> dict[str, float]:
    """格式化频域特征为字典。"""
    s, e, c = features.spectrum, features.envelope, features.cepstrum
    return {
        f"{metric}_peak_frequency": s.peak_frequency,
        f"{metric}_peak_amplitude": s.peak_amplitude,
        f"{metric}_spectral_centroid": s.spectral_centroid,
        f"{metric}_spectral_bandwidth": s.spectral_bandwidth,
        f"{metric}_spectral_rolloff": s.spectral_rolloff,
        f"{metric}_spectral_kurtosis": s.spectral_kurtosis,
        f"{metric}_spectral_skewness": s.spectral_skewness,
        f"{metric}_harmonic_ratio": s.harmonic_ratio,
        f"{metric}_envelope_peak": e.envelope_peak,
        f"{metric}_envelope_rms": e.envelope_rms,
        f"{metric}_envelope_creest_factor": e.envelope_creest_factor,
        f"{metric}_envelope_clearance_factor": e.envelope_clearance_factor,
        f"{metric}_cepstrum_peak": c.cepstrum_peak,
        f"{metric}_cepstrum_rms": c.cepstrum_rms,
        f"{metric}_cepstrum_first_quefrency": c.cepstrum_first_quefrency,
        f"{metric}_cepstrum_harmonic_ratio": c.cepstrum_harmonic_ratio,
    }
