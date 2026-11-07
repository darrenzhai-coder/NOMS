"""API 响应模型：数据分类目录（F-DATA-04）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from nom.application.data_catalog import CatalogReport

__all__ = [
    "CatalogEntryModel",
    "CatalogFieldModel",
    "CatalogObjectModel",
    "CatalogReportModel",
    "to_catalog_model",
]


class CatalogFieldModel(BaseModel):
    """存储规则字段声明。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="字段名")
    type: str = Field(description="数据类型")
    required: bool = Field(description="是否必备")
    description: str = Field(default="", description="字段说明")
    allowed_values: list[str] = Field(default_factory=list, description="取值域；空表示不限")


class CatalogObjectModel(BaseModel):
    """运行侧存储对象核验结果。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="对象名（文件名、表名或目录名）")
    observed_fields: list[str] = Field(default_factory=list, description="实际观测到的字段")
    missing_required_fields: list[str] = Field(default_factory=list, description="缺失的必备字段")
    detail: str = Field(default="", description="核验说明")


class CatalogEntryModel(BaseModel):
    """一类数据的目录条目。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(description="分类码：time_series/structured/unstructured")
    name: str = Field(description="分类名称")
    storage_form: str = Field(description="存储形态")
    locator: str = Field(description="存储位置说明")
    requires_quality: bool = Field(description="是否要求质量位")
    declared_fields: list[CatalogFieldModel] = Field(description="声明的字段")
    objects: list[CatalogObjectModel] = Field(description="运行侧核验对象")
    implemented: bool = Field(description="该类数据是否已在运行侧核验通过")


class CatalogReportModel(BaseModel):
    """目录报告。"""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(description="规则目录版本")
    ok: bool = Field(description="三类规则齐备且全部核验通过")
    issues: list[str] = Field(default_factory=list, description="未满足项与原因")
    entries: list[CatalogEntryModel] = Field(description="分类条目")


def to_catalog_model(report: CatalogReport) -> CatalogReportModel:
    """把应用层报告转换为响应模型（显式字段映射，避免跨层裸 dict）。"""
    return CatalogReportModel(
        version=report.version,
        ok=report.ok,
        issues=list(report.issues),
        entries=[
            CatalogEntryModel(
                code=entry.code,
                name=entry.name,
                storage_form=entry.storage_form,
                locator=entry.locator,
                requires_quality=entry.requires_quality,
                declared_fields=[
                    CatalogFieldModel(
                        name=field.name,
                        type=field.data_type,
                        required=field.required,
                        description=field.description,
                        allowed_values=list(field.allowed_values),
                    )
                    for field in entry.declared_fields
                ],
                objects=[
                    CatalogObjectModel(
                        name=obj.name,
                        observed_fields=list(obj.observed_fields),
                        missing_required_fields=list(obj.missing_required_fields),
                        detail=obj.detail,
                    )
                    for obj in entry.objects
                ],
                implemented=entry.implemented,
            )
            for entry in report.entries
        ],
    )
