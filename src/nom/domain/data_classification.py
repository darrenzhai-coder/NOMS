"""领域层：数据分类与存储规则注册（F-DATA-04、GB/T 46129—2025 6.1.4.2）。

标准要求"按时序数据、结构化数据、非结构化数据等进行分类，并按照规定
的存储规则（例如：位号、时间戳、数据值、质量位等）进行存储与调用"。

本模块只定义取值对象与纯校验函数：不读配置、不做 I/O、不依赖 Pydantic。
规则数据由 ``config/data-classification.yaml`` 提供，经适配器加载后构造本
模块对象；这样新增分类或字段只改配置，不改领域代码（C-DOM-03/05/09）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from nom.domain.quality import QUALITY_VALUES

__all__ = [
    "DataCategory",
    "DataClassificationCatalog",
    "StorageField",
    "StorageObjectObservation",
    "StorageRule",
    "validate_catalog",
]

_FIELD_NAME = re.compile(r"^[a-z][a-z0-9_]*$")

_CATEGORY_LABELS: dict[str, str] = {
    "time_series": "时序数据",
    "structured": "结构化数据",
    "unstructured": "非结构化数据",
}


class DataCategory(StrEnum):
    """国家标准 6.1.4.2 要求的三类数据。"""

    TIME_SERIES = "time_series"
    STRUCTURED = "structured"
    UNSTRUCTURED = "unstructured"

    @property
    def label(self) -> str:
        """返回面向用户的中文名称。"""
        return _CATEGORY_LABELS[self.value]


@dataclass(frozen=True, slots=True)
class StorageField:
    """存储规则中的单个字段定义（不可变值对象）。"""

    name: str
    data_type: str
    required: bool = True
    description: str = ""
    allowed_values: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _FIELD_NAME.match(self.name):
            raise ValueError(
                f"非法字段名 {self.name!r}：必须为 snake_case（小写字母开头，仅含小写字母、数字、下划线）"
            )
        if not self.data_type.strip():
            raise ValueError(f"字段 {self.name} 缺少类型")
        if self.allowed_values and len(set(self.allowed_values)) != len(self.allowed_values):
            raise ValueError(f"字段 {self.name} 的 allowed_values 存在重复值")


@dataclass(frozen=True, slots=True)
class StorageRule:
    """一类数据的存储规则（不可变值对象）。

    ``scope`` 为该分类在运行侧的核验对象：时序为文件通配，结构化为表名，
    非结构化为目录名。``scope`` 只是核验范围，不构成存储实现本身。
    """

    category: DataCategory
    name: str
    storage_form: str
    locator: str
    scope: tuple[str, ...]
    fields: tuple[StorageField, ...]
    requires_quality: bool = False

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError(f"分类 {self.category.value} 缺少名称")
        if not self.storage_form.strip():
            raise ValueError(f"分类 {self.category.value} 缺少存储形态")
        if not self.locator.strip():
            raise ValueError(f"分类 {self.category.value} 缺少存储位置说明")
        if not self.scope:
            raise ValueError(f"分类 {self.category.value} 缺少核验范围 scope")
        if any(not str(item).strip() for item in self.scope):
            raise ValueError(f"分类 {self.category.value} 的 scope 含空项")
        if not self.fields:
            raise ValueError(f"分类 {self.category.value} 未定义任何字段")
        names = [field.name for field in self.fields]
        if len(set(names)) != len(names):
            raise ValueError(f"分类 {self.category.value} 的字段存在重复")
        if self.requires_quality and "quality" not in names:
            raise ValueError(f"分类 {self.category.value} 要求质量位，但未定义 quality 字段")

    def required_field_names(self) -> tuple[str, ...]:
        """返回必备字段名（保持配置顺序）。"""
        return tuple(field.name for field in self.fields if field.required)

    def field_for(self, name: str) -> StorageField | None:
        """按字段名查询定义；不存在返回 ``None``。"""
        for field in self.fields:
            if field.name == name:
                return field
        return None


@dataclass(frozen=True, slots=True)
class DataClassificationCatalog:
    """分类与存储规则目录（不可变聚合根）。"""

    version: str
    rules: tuple[StorageRule, ...]

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValueError("分类目录缺少版本号")
        if not self.rules:
            raise ValueError("分类目录不能为空")
        categories = [rule.category for rule in self.rules]
        if len(set(categories)) != len(categories):
            raise ValueError("分类目录存在重复分类")

    def rule_for(self, category: DataCategory) -> StorageRule | None:
        """返回指定分类的规则；不存在返回 ``None``。"""
        for rule in self.rules:
            if rule.category is category:
                return rule
        return None

    def categories(self) -> tuple[DataCategory, ...]:
        """返回已注册的分类（保持配置顺序）。"""
        return tuple(rule.category for rule in self.rules)


@dataclass(frozen=True, slots=True)
class StorageObjectObservation:
    """运行侧单个存储对象的字段观测结果（由适配器探测得出）。

    ``observed_fields`` 为空表示无法核验，**不得**据此推断字段已存在。
    """

    name: str
    observed_fields: tuple[str, ...]
    detail: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("存储对象名称不能为空")


def validate_catalog(catalog: DataClassificationCatalog) -> tuple[str, ...]:
    """校验目录是否覆盖三类数据且质量位定义与领域口径一致。

    纯函数；返回问题列表（空元组表示通过）。问题不因某类"暂未实现"而忽略，
    因为标准要求的是分类与规则本身必须完整。
    """
    issues: list[str] = []
    present = set(catalog.categories())
    for category in DataCategory:
        if category not in present:
            issues.append(f"{category.value}: 缺少分类规则")

    for rule in catalog.rules:
        if not rule.requires_quality:
            continue
        quality = rule.field_for("quality")
        if quality is None:
            issues.append(f"{rule.category.value}: 要求质量位但未定义 quality 字段")
            continue
        if not quality.required:
            issues.append(f"{rule.category.value}: quality 必须为必备字段")
        if quality.data_type.upper() != "TEXT":
            issues.append(f"{rule.category.value}: quality 字段类型必须为 TEXT")
        if set(quality.allowed_values) != set(QUALITY_VALUES):
            issues.append(
                f"{rule.category.value}: quality 取值域必须为 {sorted(QUALITY_VALUES)}，"
                f"当前为 {sorted(quality.allowed_values)}"
            )
    return tuple(issues)
