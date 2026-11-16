"""适配器：加载特征计算 YAML（F-FEAT-01、C-DOM-03/05/09）。

配置是规则唯一来源（C-DOM-03）。本模块扫描 ``config/rules/feature.yaml`` 文件，
解析为 ``FeatureRules`` 值对象。

未知键、类型错误、缺字段一律失败，避免拼写错误被静默忽略。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from nom.domain.normalization import NormalizationConfig, NormalizationMethod
from nom.domain.spectral import EnvelopeConfig, SpectralConfig

__all__ = [
    "FeatureRules",
    "FeatureRulesConfigError",
    "load_feature_rules",
]


# ---------------------------------------------------------------------------
# 顶层键
# ---------------------------------------------------------------------------

_TOP_KEYS = {"features"}
_FEATURES_KEYS = {"version", "normalization", "spectral", "envelope"}
_NORM_KEYS = {"metric", "method", "range_min", "range_max", "window_size", "iqr_multiplier"}
_SPECTRAL_KEYS = {
    "metric",
    "fft_length",
    "window",
    "sampling_rate",
    "band_low",
    "band_mid",
    "band_high",
}
_ENVELOPE_KEYS = {"metric", "bandpass_low", "bandpass_high", "sampling_rate", "fft_length"}
_BAND_KEYS = {"min", "max"}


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

        # 检查 metric 重复
        def _check_duplicates(items: Sequence[Any], key_attr: str, name: str) -> None:
            seen: list[str] = []
            for item in items:
                m = getattr(item, key_attr)
                seen.append(m)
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


# ---------------------------------------------------------------------------
# 解析辅助
# ---------------------------------------------------------------------------


def _expect_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise FeatureRulesConfigError(f"{where} 必须是映射")
    return value


def _expect_keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise FeatureRulesConfigError(f"{where} 含未知键：{', '.join(sorted(unknown))}")


def _expect_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FeatureRulesConfigError(f"{where} 必须是非空字符串")
    return value.strip()


def _expect_float(value: Any, where: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise FeatureRulesConfigError(f"{where} 必须是数值") from exc


def _expect_int(value: Any, where: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise FeatureRulesConfigError(f"{where} 必须是整数") from exc


def _parse_band(raw: Any, where: str) -> tuple[float, float]:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _BAND_KEYS, where)
    lo = _expect_float(item.get("min"), f"{where}.min")
    hi = _expect_float(item.get("max"), f"{where}.max")
    if lo >= hi:
        raise FeatureRulesConfigError(f"{where}: min({lo}) 必须 < max({hi})")
    return (lo, hi)


def _parse_normalization_method(value: Any, where: str) -> NormalizationMethod:
    s = _expect_str(value, where)
    try:
        return NormalizationMethod(s)
    except ValueError as exc:
        allowed = ", ".join(m.value for m in NormalizationMethod)
        raise FeatureRulesConfigError(f"{where}={s!r} 非法；允许值：{allowed}") from exc


def _parse_normalization_entry(raw: Any, where: str) -> NormalizationRuleEntry:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _NORM_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    method = _parse_normalization_method(item.get("method"), f"{where}.method")

    kwargs: dict[str, Any] = {"method": method}

    if "range_min" in item:
        kwargs["range_min"] = _expect_float(item["range_min"], f"{where}.range_min")
    if "range_max" in item:
        kwargs["range_max"] = _expect_float(item["range_max"], f"{where}.range_max")
    if "window_size" in item:
        kwargs["window_size"] = _expect_int(item["window_size"], f"{where}.window_size")
    if "iqr_multiplier" in item:
        kwargs["iqr_multiplier"] = _expect_float(item["iqr_multiplier"], f"{where}.iqr_multiplier")

    try:
        config = NormalizationConfig(**kwargs)
    except ValueError as exc:
        raise FeatureRulesConfigError(f"{where}: {exc}") from exc

    return NormalizationRuleEntry(metric=metric, config=config)


def _parse_spectral_entry(raw: Any, where: str) -> SpectralRuleEntry:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _SPECTRAL_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    fft_length = _expect_int(item.get("fft_length"), f"{where}.fft_length")
    window = _expect_str(item.get("window"), f"{where}.window")
    sampling_rate = _expect_float(item.get("sampling_rate"), f"{where}.sampling_rate")

    band_low = _parse_band(item.get("band_low"), f"{where}.band_low")
    band_mid = _parse_band(item.get("band_mid"), f"{where}.band_mid")
    band_high = _parse_band(item.get("band_high"), f"{where}.band_high")

    try:
        config = SpectralConfig(
            fft_length=fft_length,
            window=window,
            sampling_rate=sampling_rate,
            band_low=band_low,
            band_mid=band_mid,
            band_high=band_high,
        )
    except ValueError as exc:
        raise FeatureRulesConfigError(f"{where}: {exc}") from exc

    return SpectralRuleEntry(metric=metric, config=config)


def _parse_envelope_entry(raw: Any, where: str) -> EnvelopeRuleEntry:
    item = _expect_mapping(raw, where)
    _expect_keys(item, _ENVELOPE_KEYS, where)

    metric = _expect_str(item.get("metric"), f"{where}.metric")
    bandpass_low = _expect_float(item.get("bandpass_low"), f"{where}.bandpass_low")
    bandpass_high = _expect_float(item.get("bandpass_high"), f"{where}.bandpass_high")
    sampling_rate = _expect_float(item.get("sampling_rate"), f"{where}.sampling_rate")
    fft_length = _expect_int(item.get("fft_length"), f"{where}.fft_length")

    try:
        config = EnvelopeConfig(
            bandpass_low=bandpass_low,
            bandpass_high=bandpass_high,
            sampling_rate=sampling_rate,
            fft_length=fft_length,
        )
    except ValueError as exc:
        raise FeatureRulesConfigError(f"{where}: {exc}") from exc

    return EnvelopeRuleEntry(metric=metric, config=config)


# ---------------------------------------------------------------------------
# 主加载函数
# ---------------------------------------------------------------------------


def load_feature_rules(path: Path) -> FeatureRules:
    """从 YAML 读取并校验特征规则；任何问题都抛配置错误。"""
    if not path.is_file():
        raise FeatureRulesConfigError(f"特征规则配置不存在：{path}")

    text = path.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise FeatureRulesConfigError(f"特征规则配置 YAML 解析失败：{exc}") from exc

    if raw is None:
        raise FeatureRulesConfigError("特征规则配置为空")

    root = _expect_mapping(raw, "根节点")
    _expect_keys(root, _TOP_KEYS, "根节点")

    section = _expect_mapping(root.get("features"), "features")
    _expect_keys(section, _FEATURES_KEYS, "features")

    version = _expect_str(section.get("version"), "features.version")

    norm_raw = section.get("normalization", [])
    if not isinstance(norm_raw, list):
        raise FeatureRulesConfigError("features.normalization 必须是列表")

    spectral_raw = section.get("spectral", [])
    if not isinstance(spectral_raw, list):
        raise FeatureRulesConfigError("features.spectral 必须是列表")

    envelope_raw = section.get("envelope", [])
    if not isinstance(envelope_raw, list):
        raise FeatureRulesConfigError("features.envelope 必须是列表")

    normalization = tuple(
        _parse_normalization_entry(item, f"features.normalization[{index}]")
        for index, item in enumerate(norm_raw)
    )
    spectral = tuple(
        _parse_spectral_entry(item, f"features.spectral[{index}]")
        for index, item in enumerate(spectral_raw)
    )
    envelope = tuple(
        _parse_envelope_entry(item, f"features.envelope[{index}]")
        for index, item in enumerate(envelope_raw)
    )

    try:
        rules = FeatureRules(
            version=version,
            normalization=normalization,
            spectral=spectral,
            envelope=envelope,
        )
    except ValueError as exc:
        raise FeatureRulesConfigError(f"特征规则非法：{exc}") from exc

    return rules
