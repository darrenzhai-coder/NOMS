"""领域层：规则注册表值对象与端口（F-SYS-01、C-DOM-03/05/09）。

规则注册表聚合所有规则类型（清洗/诊断/预警）的元数据，
提供统一的查询与版本管理能力。
承接 GB/T 46129—2025 6.1.3.3（规则配置管理）、7.3.7（规则版本追溯）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

__all__ = [
    "RuleEntry",
    "RuleRegistry",
    "RuleTypeError",
    "RuleType",
]


class RuleType(StrEnum):
    """规则类型枚举。"""

    CLEANING = "cleaning"
    DIAGNOSIS = "diagnosis"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class RuleEntry:
    """规则条目元数据（不可变）。

    用于规则注册表索引，不持有规则内容详情，
    仅记录规则的标识、类型、版本、内容哈希与加载时间。
    """

    name: str
    type: RuleType
    version: str
    content_sha256: str
    loaded_at: datetime
    path: str = ""
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("规则名称不能为空")
        if not self.version.strip():
            raise ValueError("规则版本号不能为空")
        if not self.content_sha256 or len(self.content_sha256) != 64:
            raise ValueError("content_sha256 必须为 64 位十六进制字符串")


class RuleTypeError(ValueError):
    """规则类型错误。"""

    def __init__(self, rule_type: str, message: str) -> None:
        self.rule_type = rule_type
        super().__init__(message)


@runtime_checkable
class RuleRegistry(Protocol):
    """规则注册表端口（F-SYS-01）。

    实现方负责从 YAML 配置加载规则并提供查询接口。
    业务代码依赖此端口，不依赖具体实现。
    """

    def get_rules(self, rule_type: RuleType | None = None) -> tuple[RuleEntry, ...]:
        """查询规则条目。

        参数:
            rule_type: 规则类型，None 表示查询全部。

        返回:
            规则条目元组，按 name 排序。
        """
        ...

    def get_rule(self, name: str, rule_type: RuleType) -> RuleEntry | None:
        """按名称与类型查询单个规则条目。

        参数:
            name: 规则名称。
            rule_type: 规则类型。

        返回:
            规则条目，未找到返回 None。
        """
        ...

    def reload(self) -> None:
        """重新加载所有规则。

        清空现有注册表并重新扫描配置目录。
        """
        ...

    def validate(self, entry: RuleEntry) -> tuple[str, ...]:
        """校验规则条目。

        参数:
            entry: 待校验的规则条目。

        返回:
            问题列表，空元组表示通过。
        """
        ...

    @property
    def loaded_at(self) -> datetime:
        """规则注册表加载时间。"""
        ...

    @property
    def version(self) -> str:
        """规则注册表版本。"""
        ...
