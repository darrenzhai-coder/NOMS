"""领域层：特征规则聚合根（F-FEAT-01）。

规则解析在适配器（``nom.adapters.feature_loader``）完成，聚合根与值对象
留在领域层，供应用服务直接依赖（C-ARCH-01）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from nom.domain.normalization import NormalizationConfig
from nom.domain.spectral import EnvelopeConfig, SpectralConfig

__all__ = [
    "EnvelopeRuleEntry",
    "FeatureRules",
    "FeatureRulesConfigError",
    "NormalizationRuleEntry",
    "SpectralRuleEntry",
]


class FeatureRulesConfigError(ValueError):
    """特征规则配置非法；启动与校验脚本都必须因此失败。"""


@dataclass(frozen=True, slots=True)
class NormalizationRuleEntry:
    """单测点归一化规则条目。"""

    metric: str
    config: NormalizationConfig


@dataclass(frozen=True, slots=True)
class SpectralRuleEntry:
    """单测点频域特征规则条目。"""

    metric: str
    config: SpectralConfig


@dataclass(frozen=True, slots=True)
class EnvelopeRuleEntry:
    """单测点包络分析规则条目。"""

    metric: str
    config: EnvelopeConfig


@dataclass(frozen=True, slots=True)
class FeatureRules:
    """特征规则聚合根（不可变）。"""

    version: str
    normalization: tuple[NormalizationRuleEntry, ...]
    spectral: tuple[SpectralRuleEntry, ...]
    envelope: tuple[EnvelopeRuleEntry, ...]

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValueError("特征规则版本号不能为空")

        def _check_duplicates(items: Sequence[Any], key_attr: str, name: str) -> None:
            seen: list[str] = []
            for item in items:
                seen.append(getattr(item, key_attr))
            if len(set(seen)) != len(seen):
                raise ValueError(f"{name} 规则存在重复 metric")

        _check_duplicates(self.normalization, "metric", "归一化")
        _check_duplicates(self.spectral, "metric", "频域")
        _check_duplicates(self.envelope, "metric", "包络")

    def normalization_for(self, metric: str) -> NormalizationConfig | None:
        """按 metric 查询归一化配置。"""
        for entry in self.normalization:
            if entry.metric == metric:
                return entry.config
        return None

    def spectral_for(self, metric: str) -> SpectralConfig | None:
        """按 metric 查询频域特征配置。"""
        for entry in self.spectral:
            if entry.metric == metric:
                return entry.config
        return None

    def envelope_for(self, metric: str) -> EnvelopeConfig | None:
        """按 metric 查询包络分析配置。"""
        for entry in self.envelope:
            if entry.metric == metric:
                return entry.config
        return None
