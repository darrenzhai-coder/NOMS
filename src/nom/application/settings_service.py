"""平台配置编辑应用服务（G17、F-SYS-01、GB/T 46129 7.5.4）。

- 读取：阈值、保留期、外部数据源（脱敏，不含令牌）；
- 写入：先构造候选 ``Settings`` 并用领域值对象 + ``Settings.validate()`` 校验，
  校验通过后才调用持久化回调；失败不落盘、不改内存值。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from nom.application.config import (
    ExternalSourceConfig,
    RetentionConfig,
    Settings,
)
from nom.domain.config_schema import (
    ConfidenceThresholds,
    HealthWeights,
    QualityGateThresholds,
)

__all__ = [
    "DataSourcePatch",
    "DataSourceView",
    "RetentionPatch",
    "RetentionView",
    "SettingsPatch",
    "SettingsService",
    "SettingsSnapshot",
    "SettingsValidationError",
    "ThresholdPatch",
    "ThresholdView",
]


class SettingsValidationError(ValueError):
    """配置校验或持久化失败（不修改内存与磁盘原值）。"""

    def __init__(self, messages: tuple[str, ...]) -> None:
        super().__init__("；".join(messages))
        self.messages = messages


@dataclass(frozen=True, slots=True)
class ThresholdView:
    """阈值视图。"""

    confidence_high: float
    confidence_low: float
    min_valid_sensors: int
    health_weights: tuple[int, int, int, int]
    quality_jump_rate_limit: float
    quality_flatline_points: int


@dataclass(frozen=True, slots=True)
class RetentionView:
    """保留期视图。"""

    retention_days: int
    refueling_cycle_days: int
    time_series_days: int
    structured_days: int
    unstructured_days: int
    audit_days: int


@dataclass(frozen=True, slots=True)
class DataSourceView:
    """外部数据源视图（不含 ``auth_token``）。"""

    name: str
    type: str
    endpoint: str
    poll_interval_ms: int
    timeout_seconds: float
    quality_fallback: str


@dataclass(frozen=True, slots=True)
class SettingsSnapshot:
    """设置页读取快照。"""

    thresholds: ThresholdView
    retention: RetentionView
    data_sources: tuple[DataSourceView, ...]


@dataclass(frozen=True, slots=True)
class ThresholdPatch:
    """阈值更新请求（全部必填）。"""

    confidence_high: float
    confidence_low: float
    min_valid_sensors: int
    health_weights: tuple[int, int, int, int]
    quality_jump_rate_limit: float
    quality_flatline_points: int


@dataclass(frozen=True, slots=True)
class RetentionPatch:
    """保留期更新请求（全部必填）。"""

    retention_days: int
    time_series_days: int
    structured_days: int
    unstructured_days: int
    audit_days: int


@dataclass(frozen=True, slots=True)
class DataSourcePatch:
    """外部数据源非敏感字段更新请求（按 name 匹配现有源）。"""

    name: str
    poll_interval_ms: int
    timeout_seconds: float
    quality_fallback: str


@dataclass(frozen=True, slots=True)
class SettingsPatch:
    """设置更新补丁；``None`` 表示该分组保持不变。"""

    thresholds: ThresholdPatch | None = None
    retention: RetentionPatch | None = None
    data_sources: tuple[DataSourcePatch, ...] | None = None


class SettingsService:
    """持有当前配置并提供受控更新。"""

    __slots__ = ("_settings", "_persist")

    def __init__(
        self,
        settings: Settings,
        persist: Callable[[Settings], None] | None = None,
    ) -> None:
        self._settings = settings
        self._persist = persist

    def current(self) -> Settings:
        """返回当前生效配置（自检/页面应使用此值）。"""
        return self._settings

    def snapshot(self) -> SettingsSnapshot:
        """返回设置页读取快照。"""
        settings = self._settings
        data = settings.data
        diagnosis = settings.diagnosis
        return SettingsSnapshot(
            thresholds=ThresholdView(
                confidence_high=diagnosis.confidence_high,
                confidence_low=diagnosis.confidence_low,
                min_valid_sensors=diagnosis.min_valid_sensors,
                health_weights=diagnosis.health_weights,
                quality_jump_rate_limit=data.quality_gate.jump_rate_limit,
                quality_flatline_points=data.quality_gate.flatline_points,
            ),
            retention=RetentionView(
                retention_days=data.retention_days,
                refueling_cycle_days=data.refueling_cycle_days,
                time_series_days=data.retention.time_series_days,
                structured_days=data.retention.structured_days,
                unstructured_days=data.retention.unstructured_days,
                audit_days=data.retention.audit_days,
            ),
            data_sources=tuple(
                DataSourceView(
                    name=source.name,
                    type=source.type,
                    endpoint=source.endpoint,
                    poll_interval_ms=source.poll_interval_ms,
                    timeout_seconds=source.timeout_seconds,
                    quality_fallback=source.quality_fallback,
                )
                for source in settings.external_sources.sources
            ),
        )

    def update(self, patch: SettingsPatch) -> Settings:
        """校验并应用补丁；任何失败都保持内存与磁盘原值不变。"""
        candidate = self._build_candidate(patch)
        issues = candidate.validate()
        if issues:
            raise SettingsValidationError(
                tuple(f"{issue.field} {issue.message}" for issue in issues)
            )
        if self._persist is not None:
            try:
                self._persist(candidate)
            except Exception as exc:  # noqa: BLE001 - 写入失败必须保持原值
                raise SettingsValidationError((f"配置写入失败：{exc}",)) from exc
        self._settings = candidate
        return candidate

    def _build_candidate(self, patch: SettingsPatch) -> Settings:
        """构造候选配置并做领域值对象校验。"""
        settings = self._settings
        diagnosis = settings.diagnosis
        data = settings.data

        if patch.thresholds is not None:
            try:
                confidence = ConfidenceThresholds(
                    high=patch.thresholds.confidence_high,
                    low=patch.thresholds.confidence_low,
                )
                weights = HealthWeights(*patch.thresholds.health_weights)
                gate = QualityGateThresholds(
                    jump_rate_limit=patch.thresholds.quality_jump_rate_limit,
                    flatline_points=patch.thresholds.quality_flatline_points,
                )
            except (TypeError, ValueError) as exc:
                raise SettingsValidationError((str(exc),)) from exc
            diagnosis = replace(
                diagnosis,
                confidence_high=confidence.high,
                confidence_low=confidence.low,
                min_valid_sensors=patch.thresholds.min_valid_sensors,
                health_weights=(
                    int(weights.anomaly),
                    int(weights.fault_prob),
                    int(weights.life_consumed),
                    int(weights.rul_low),
                ),
            )
            data = replace(
                data,
                quality_gate=replace(
                    data.quality_gate,
                    jump_rate_limit=gate.jump_rate_limit,
                    flatline_points=gate.flatline_points,
                ),
            )

        if patch.retention is not None:
            data = replace(
                data,
                retention_days=patch.retention.retention_days,
                retention=RetentionConfig(
                    time_series_days=patch.retention.time_series_days,
                    structured_days=patch.retention.structured_days,
                    unstructured_days=patch.retention.unstructured_days,
                    audit_days=patch.retention.audit_days,
                ),
            )

        external = settings.external_sources
        if patch.data_sources is not None:
            current = {source.name: source for source in external.sources}
            unknown = [item.name for item in patch.data_sources if item.name not in current]
            if unknown:
                raise SettingsValidationError((f"未知数据源：{', '.join(sorted(unknown))}",))
            updated: list[ExternalSourceConfig] = []
            patched = {item.name: item for item in patch.data_sources}
            for source in external.sources:
                item = patched.get(source.name)
                if item is None:
                    updated.append(source)
                    continue
                updated.append(
                    replace(
                        source,
                        poll_interval_ms=item.poll_interval_ms,
                        timeout_seconds=item.timeout_seconds,
                        quality_fallback=item.quality_fallback,
                    )
                )
            external = replace(external, sources=tuple(updated))

        return replace(
            settings,
            diagnosis=diagnosis,
            data=data,
            external_sources=external,
        )
