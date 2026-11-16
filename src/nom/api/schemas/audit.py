"""审计查询接口的请求与响应模型（G06、GB/T 46129 7.1.3/7.5.6）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["AuditEntryPayload", "AuditExportRequest", "AuditPageData"]


class AuditEntryPayload(BaseModel):
    """审计记录视图（链字段一并返回，便于人工核验）。"""

    model_config = ConfigDict(extra="forbid")

    id: int
    ts: str
    actor: str
    role: str
    action: str
    targetType: str  # noqa: N815 - 前端契约要求驼峰字段名
    targetId: str  # noqa: N815
    result: str
    requestId: str  # noqa: N815
    detailJson: str  # noqa: N815
    prevHash: str  # noqa: N815
    hash: str


class AuditPageData(BaseModel):
    """审计分页数据。"""

    model_config = ConfigDict(extra="forbid")

    items: list[AuditEntryPayload] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    pageSize: int = 20  # noqa: N815


class AuditExportRequest(BaseModel):
    """审计 CSV 导出过滤条件（全部可选）。"""

    model_config = ConfigDict(extra="forbid")

    start: str | None = None
    end: str | None = None
    actor: str | None = None
    action: str | None = None
    result: str | None = None
