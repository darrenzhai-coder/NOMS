"""特征计算 API 路由（F-FEAT-01、GB/T 46129—2025 6.1.3.2/6.2.4/7.3.2/3）。

提供时域、频域、包络特征计算接口。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode
from nom.application.feature_service import (
    ComputeEnvelopeRequest,
    ComputeSpectralRequest,
    ComputeTimeDomainRequest,
    FeatureService,
)

__all__ = [
    "create_features_router",
    "inject_feature_service",
]

_LOGGER = logging.getLogger("nom.api.features")

# 运行时注入的特征服务实例
_feature_service: FeatureService | None = None


@dataclass(frozen=True, slots=True)
class TimeDomainFeatureResponse:
    """时域特征响应。"""

    rms: float
    peak: float
    peak_to_peak: float
    kurtosis: float
    skewness: float
    crest_factor: float
    margin_factor: float
    impulse_factor: float
    shape_factor: float
    metric: str
    computed_at: str


@dataclass(frozen=True, slots=True)
class SpectralFeatureResponse:
    """频域特征响应。"""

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
    metric: str
    computed_at: str


@dataclass(frozen=True, slots=True)
class EnvelopeFeatureResponse:
    """包络特征响应。"""

    envelope_kurtosis: float
    envelope_skewness: float
    envelope_crest_factor: float
    bearing_fault_freq_hz: float | None
    bpfo_hz: float | None
    bpfi_hz: float | None
    metric: str
    computed_at: str


def create_features_router() -> APIRouter:
    """创建特征计算路由。"""
    router = APIRouter(tags=["特征计算"])

    @router.get(
        "/api/features/time-domain",
        response_model=Envelope,
        summary="时域特征计算",
        description="计算指定测点的时域特征（RMS、峰值、峭度等）。",
    )
    async def features_time_domain(metric: str, data: list[float] | None = None) -> Envelope:
        """时域特征计算。"""
        if _feature_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="特征服务未装配",
            )

        if not metric.strip():
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="metric 不能为空",
            )

        if not data:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="data 不能为空",
            )

        try:
            request = ComputeTimeDomainRequest(metric=metric, data=tuple(data))
            feature = _feature_service.compute_time_domain(request)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("时域特征计算失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"时域特征计算失败：{exc}",
            )

        return Envelope.success(
            TimeDomainFeatureResponse(
                rms=feature.rms,
                peak=feature.peak,
                peak_to_peak=feature.peak_to_peak,
                kurtosis=feature.kurtosis,
                skewness=feature.skewness,
                crest_factor=feature.crest_factor,
                margin_factor=feature.margin_factor,
                impulse_factor=feature.impulse_factor,
                shape_factor=feature.shape_factor,
                metric=metric,
                computed_at=datetime.utcnow().isoformat(),
            )
        )

    @router.get(
        "/api/features/spectral",
        response_model=Envelope,
        summary="频域特征计算",
        description="计算指定测点的频域特征（峰值频率、频带能量、谱质心等）。",
    )
    async def features_spectral(metric: str, data: list[float] | None = None) -> Envelope:
        """频域特征计算。"""
        if _feature_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="特征服务未装配",
            )

        if not metric.strip():
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="metric 不能为空",
            )

        if not data:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="data 不能为空",
            )

        try:
            request = ComputeSpectralRequest(metric=metric, data=tuple(data))
            feature = _feature_service.compute_spectral(request)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("频域特征计算失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"频域特征计算失败：{exc}",
            )

        return Envelope.success(
            SpectralFeatureResponse(
                freq_peak_hz=feature.freq_peak_hz,
                peak_amplitude=feature.peak_amplitude,
                band_energy_low=feature.band_energy_low,
                band_energy_mid=feature.band_energy_mid,
                band_energy_high=feature.band_energy_high,
                total_energy=feature.total_energy,
                spectral_centroid=feature.spectral_centroid,
                spectral_kurtosis=feature.spectral_kurtosis,
                crest_factor=feature.crest_factor,
                fft_length=feature.fft_length,
                sampling_rate=feature.sampling_rate,
                metric=metric,
                computed_at=datetime.utcnow().isoformat(),
            )
        )

    @router.get(
        "/api/features/envelope",
        response_model=Envelope,
        summary="包络特征计算",
        description="计算指定测点的包络特征（包络峭度、偏度、峰值因子等）。",
    )
    async def features_envelope(metric: str, data: list[float] | None = None) -> Envelope:
        """包络特征计算。"""
        if _feature_service is None:
            return Envelope.failure(
                ErrorCode.UNAVAILABLE,
                message="特征服务未装配",
            )

        if not metric.strip():
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="metric 不能为空",
            )

        if not data:
            return Envelope.failure(
                ErrorCode.BAD_REQUEST,
                message="data 不能为空",
            )

        try:
            request = ComputeEnvelopeRequest(metric=metric, data=tuple(data))
            feature = _feature_service.compute_envelope(request)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("包络特征计算失败")
            return Envelope.failure(
                ErrorCode.INTERNAL,
                message=f"包络特征计算失败：{exc}",
            )

        return Envelope.success(
            EnvelopeFeatureResponse(
                envelope_kurtosis=feature.envelope_kurtosis,
                envelope_skewness=feature.envelope_skewness,
                envelope_crest_factor=feature.envelope_crest_factor,
                bearing_fault_freq_hz=feature.bearing_fault_freq_hz,
                bpfo_hz=feature.bpfo_hz,
                bpfi_hz=feature.bpfi_hz,
                metric=metric,
                computed_at=datetime.utcnow().isoformat(),
            )
        )

    return router


def inject_feature_service(service: FeatureService) -> None:
    """注入特征服务实例（由 bootstrap 调用）。"""
    global _feature_service
    _feature_service = service
    _LOGGER.info("特征服务已装配：%s", type(service).__name__)
