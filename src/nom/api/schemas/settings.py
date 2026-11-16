"""平台配置读写接口模型（G17、F-SYS-01）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "DataSourcePayload",
    "DataSourceUpdate",
    "HealthWeightsPayload",
    "RetentionPayload",
    "RetentionUpdate",
    "SettingsUpdateRequest",
    "SettingsView",
    "ThresholdPayload",
]


class HealthWeightsPayload(BaseModel):
    """健康评分权重（四项之和必须为 100）。"""

    model_config = ConfigDict(extra="forbid")

    anomaly: int
    faultProb: int  # noqa: N815
    lifeConsumed: int  # noqa: N815
    rulLow: int  # noqa: N815


class ThresholdPayload(BaseModel):
    """阈值视图/更新载荷（全部字段必填）。"""

    model_config = ConfigDict(extra="forbid")

    confidenceHigh: float  # noqa: N815
    confidenceLow: float  # noqa: N815
    minValidSensors: int  # noqa: N815
    healthWeights: HealthWeightsPayload  # noqa: N815
    qualityJumpRateLimit: float  # noqa: N815
    qualityFlatlinePoints: int  # noqa: N815


class RetentionPayload(BaseModel):
    """保留期视图。"""

    model_config = ConfigDict(extra="forbid")

    retentionDays: int  # noqa: N815
    refuelingCycleDays: int  # noqa: N815
    timeSeriesDays: int  # noqa: N815
    structuredDays: int  # noqa: N815
    unstructuredDays: int  # noqa: N815
    auditDays: int  # noqa: N815


class RetentionUpdate(BaseModel):
    """保留期更新载荷（换料周期只读，由配置维护）。"""

    model_config = ConfigDict(extra="forbid")

    retentionDays: int  # noqa: N815
    timeSeriesDays: int  # noqa: N815
    structuredDays: int  # noqa: N815
    unstructuredDays: int  # noqa: N815
    auditDays: int  # noqa: N815


class DataSourcePayload(BaseModel):
    """外部数据源视图（不含认证令牌）。"""

    model_config = ConfigDict(extra="forbid")

    name: str
    type: str
    endpoint: str
    pollIntervalMs: int  # noqa: N815
    timeoutSeconds: float  # noqa: N815
    qualityFallback: str  # noqa: N815


class DataSourceUpdate(BaseModel):
    """外部数据源非敏感字段更新（按 name 匹配）。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    pollIntervalMs: int = Field(ge=0)  # noqa: N815
    timeoutSeconds: float = Field(gt=0)  # noqa: N815
    qualityFallback: str  # noqa: N815


class SettingsView(BaseModel):
    """设置页读取数据。"""

    model_config = ConfigDict(extra="forbid")

    thresholds: ThresholdPayload
    retention: RetentionPayload
    dataSources: list[DataSourcePayload] = Field(default_factory=list)  # noqa: N815


class SettingsUpdateRequest(BaseModel):
    """设置更新请求；未提供的分组保持不变。"""

    model_config = ConfigDict(extra="forbid")

    thresholds: ThresholdPayload | None = None
    retention: RetentionUpdate | None = None
    dataSources: list[DataSourceUpdate] | None = None  # noqa: N815
