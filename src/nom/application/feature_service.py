"""应用服务：特征计算服务（F-FEAT-01、GB/T 46129—2025 6.1.3.2/6.2.4/7.3.2/3）。

提供时域、频域、包络特征计算接口，从规则 YAML 读取系数。
承接归一化预处理 + 频域/包络特征 + 数据重组标准化。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from nom.adapters.feature_loader import (
    FeatureRules,
    FeatureRulesConfigError,
    load_feature_rules,
)
from nom.domain.normalization import normalize
from nom.domain.spectral import (
    EnvelopeFeature,
    SpectralFeature,
    TimeDomainFeature,
    envelope_analysis,
    spectral_analysis,
    time_domain_features,
)

__all__ = [
    "FeatureService",
    "FeatureServiceConfigError",
    "create_feature_service",
]

_LOGGER = logging.getLogger("nom.application.feature_service")


class FeatureServiceConfigError(ValueError):
    """特征服务配置非法；启动与校验脚本都必须因此失败。"""


@dataclass(frozen=True, slots=True)
class ComputeTimeDomainRequest:
    """时域特征计算请求。"""

    metric: str
    data: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class ComputeSpectralRequest:
    """频域特征计算请求。"""

    metric: str
    data: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class ComputeEnvelopeRequest:
    """包络分析请求。"""

    metric: str
    data: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class NormalizeRequest:
    """归一化请求。"""

    metric: str
    data: tuple[float, ...]


class FeatureService:
    """特征应用服务。

    提供时域、频域、包络特征计算接口，从规则 YAML 读取系数。
    """

    def __init__(self, rules: FeatureRules) -> None:
        self._rules = rules

    def normalize(self, request: NormalizeRequest) -> tuple[float, ...]:
        """归一化预处理（F-FEAT-01、GB/T 46129—2025 6.1.3.2）。

        返回归一化后的数据；若该 metric 无归一化规则，返回原始数据。
        """
        config = self._rules.normalization_for(request.metric)
        if config is None:
            _LOGGER.debug("归一化规则不存在：%s，返回原始数据", request.metric)
            return request.data
        result = normalize(list(request.data), config)
        return tuple(result)

    def compute_time_domain(self, request: ComputeTimeDomainRequest) -> TimeDomainFeature:
        """时域特征计算（F-FEAT-01、GB/T 46129—2025 7.3.2）。

        先执行归一化（若有规则），再计算时域特征。
        """
        normalized = self.normalize(NormalizeRequest(metric=request.metric, data=request.data))
        return time_domain_features(normalized)

    def compute_spectral(self, request: ComputeSpectralRequest) -> SpectralFeature:
        """频域特征计算（F-FEAT-01、GB/T 46129—2025 6.2.4）。

        先执行归一化（若有规则），再基于配置计算频域特征。
        """
        config = self._rules.spectral_for(request.metric)
        if config is None:
            raise FeatureServiceConfigError(f"频域特征配置不存在：{request.metric}")

        normalized = self.normalize(NormalizeRequest(metric=request.metric, data=request.data))
        return spectral_analysis(normalized, config)

    def compute_envelope(self, request: ComputeEnvelopeRequest) -> EnvelopeFeature:
        """包络分析（F-FEAT-01、GB/T 46129—2025 7.3.3）。

        先执行归一化（若有规则），再基于配置计算包络特征。
        """
        config = self._rules.envelope_for(request.metric)
        if config is None:
            raise FeatureServiceConfigError(f"包络分析配置不存在：{request.metric}")

        normalized = self.normalize(NormalizeRequest(metric=request.metric, data=request.data))
        return envelope_analysis(normalized, config)

    @property
    def version(self) -> str:
        """特征规则版本。"""
        return self._rules.version


def create_feature_service(rules_dir: Path) -> FeatureService:
    """创建特征服务。

    参数:
        rules_dir: 规则目录（含 feature.yaml）。

    返回:
        特征服务实例。

    抛出:
        FeatureServiceConfigError: 配置非法。
    """
    feature_path = rules_dir / "feature.yaml"
    try:
        rules = load_feature_rules(feature_path)
    except FeatureRulesConfigError as exc:
        raise FeatureServiceConfigError(f"特征规则加载失败：{exc}") from exc

    _LOGGER.info(
        "特征服务已装配：version=%s, normalization=%d, spectral=%d, envelope=%d",
        rules.version,
        len(rules.normalization),
        len(rules.spectral),
        len(rules.envelope),
    )
    return FeatureService(rules)
