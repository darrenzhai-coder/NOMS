"""报告导出请求模型（C-API-01：禁止跨层裸 dict）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ExportFormat", "ReportExportRequest"]

ExportFormat = Literal["csv", "docx", "html", "pdf"]


class ReportExportRequest(BaseModel):
    """批量导出请求；时间与设备过滤条件与历史查询一致。"""

    model_config = ConfigDict(extra="forbid")

    format: ExportFormat = Field(default="csv", description="导出格式")
    report_ids: list[str] = Field(
        default_factory=list, description="指定报告编号；空表示按过滤条件"
    )
    equipment_id: str | None = Field(default=None, description="设备编号过滤")
    report_type: str | None = Field(default=None, description="报告类型过滤")
    start: str | None = Field(default=None, description="起始时间（含）")
    end: str | None = Field(default=None, description="结束时间（含）")
