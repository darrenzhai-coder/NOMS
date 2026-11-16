"""内部写载荷模型（D-03、ADR-0006 §3）。

只读服务把业务写封装为这些 Pydantic 模型，序列化后放入
``WriteRequest.payload_json``；``nom-writer`` 在边界重新校验，
未知字段一律拒绝（``extra="forbid"``）。载荷不包含口令明文或令牌。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "DataSourcePatchPayload",
    "DiagnosisPayload",
    "QualityGatePayload",
    "RetentionPayload",
    "SettingsUpdatePayload",
    "UserBumpSessionPayload",
    "UserCreatePayload",
    "UserDisabledPayload",
    "UserLockoutPayload",
    "UserPasswordPayload",
    "UserRolePayload",
    "UserSoftDeletePayload",
    "UserTimePayload",
    "WarningSavePayload",
]

_FROZEN = ConfigDict(extra="forbid", frozen=True)


class UserCreatePayload(BaseModel):
    """创建用户（口令已哈希，载荷不含明文）。"""

    model_config = _FROZEN

    id: str = Field(min_length=1, max_length=64)
    username: str = Field(min_length=1, max_length=64)
    password_hash: str = Field(min_length=1, max_length=256)
    salt: str = Field(min_length=1, max_length=256)
    role: str = Field(min_length=1, max_length=32)
    is_first_login: bool
    now: str = Field(description="ISO 8601 时间戳")
    created_by: str = Field(default="", max_length=128)


class UserPasswordPayload(BaseModel):
    """更新口令哈希（管理员重置 / 首登改密 / 用户改密）。"""

    model_config = _FROZEN

    user_id: str = Field(min_length=1, max_length=64)
    password_hash: str = Field(min_length=1, max_length=256)
    salt: str = Field(min_length=1, max_length=256)
    is_first_login: bool
    now: str


class UserRolePayload(BaseModel):
    """更新角色。"""

    model_config = _FROZEN

    user_id: str = Field(min_length=1, max_length=64)
    role: str = Field(min_length=1, max_length=32)
    now: str


class UserDisabledPayload(BaseModel):
    """禁用 / 启用账号。"""

    model_config = _FROZEN

    user_id: str = Field(min_length=1, max_length=64)
    disabled: bool
    now: str


class UserSoftDeletePayload(BaseModel):
    """软删除账号。"""

    model_config = _FROZEN

    user_id: str = Field(min_length=1, max_length=64)
    now: str


class UserTimePayload(BaseModel):
    """仅需用户 id 与时间的写操作。"""

    model_config = _FROZEN

    user_id: str = Field(min_length=1, max_length=64)
    now: str


class UserBumpSessionPayload(BaseModel):
    """递增会话版本。"""

    model_config = _FROZEN

    user_id: str = Field(min_length=1, max_length=64)
    now: str


class UserLockoutPayload(BaseModel):
    """设置锁定截止时间。"""

    model_config = _FROZEN

    user_id: str = Field(min_length=1, max_length=64)
    locked_until: str
    now: str


class WarningSavePayload(BaseModel):
    """UPSERT 预警记录（状态转换结果）。"""

    model_config = _FROZEN

    id: str = Field(min_length=1, max_length=128)
    equipment_id: str = Field(max_length=128)
    sensor_id: str = Field(max_length=128)
    type: str = Field(max_length=64)
    severity: str = Field(max_length=32)
    message: str = Field(max_length=2000)
    status: str = Field(max_length=32)
    created_at: str | None = None
    acknowledged_at: str | None = None
    acknowledged_by: str = Field(default="", max_length=128)
    feedback: str | None = Field(default=None, max_length=4000)
    feedback_at: str | None = None
    feedback_by: str = Field(default="", max_length=128)


class QualityGatePayload(BaseModel):
    """质量门阈值。"""

    model_config = _FROZEN

    range_check: bool
    jump_rate_limit: float
    flatline_points: int


class RetentionPayload(BaseModel):
    """分级保留期。"""

    model_config = _FROZEN

    time_series_days: int
    structured_days: int
    unstructured_days: int
    audit_days: int


class DiagnosisPayload(BaseModel):
    """诊断阈值与健康权重。"""

    model_config = _FROZEN

    confidence_high: float
    confidence_low: float
    min_valid_sensors: int
    health_weights: tuple[int, int, int, int]


class DataSourcePatchPayload(BaseModel):
    """外部数据源非敏感字段更新。"""

    model_config = _FROZEN

    name: str = Field(min_length=1, max_length=128)
    poll_interval_ms: int
    timeout_seconds: float
    quality_fallback: str = Field(max_length=16)


class SettingsUpdatePayload(BaseModel):
    """设置页可编辑、非敏感字段的完整快照。"""

    model_config = _FROZEN

    retention_days: int
    quality_gate: QualityGatePayload
    retention: RetentionPayload
    diagnosis: DiagnosisPayload
    data_sources: tuple[DataSourcePatchPayload, ...] = ()
    update_data_sources: bool = False
