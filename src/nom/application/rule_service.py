"""应用服务：规则服务（F-SYS-01）。

提供规则查询、重载与校验接口，适配 API 层调用。
承接 GB/T 46129—2025 6.1.3.3（规则配置管理）、7.3.7（规则版本追溯）。
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from nom.domain.rule_registry import (
    RuleEntry,
    RuleRegistry,
    RuleType,
)

__all__ = [
    "RuleService",
]

_LOGGER = logging.getLogger("nom.application.rule_service")


class RuleService:
    """规则应用服务。

    提供规则查询、重载与校验接口。
    依赖注入 ``RuleRegistry`` 端口实现。
    """

    def __init__(self, registry: RuleRegistry) -> None:
        self._registry = registry

    def get_rules(self, rule_type: str | None = None) -> list[RuleEntry]:
        """查询规则条目。

        参数:
            rule_type: 规则类型字符串（cleaning/diagnosis/warning），None 表示查询全部。

        返回:
            规则条目列表。

        抛出:
            ValueError: 规则类型非法。
        """
        if rule_type is None:
            return list(self._registry.get_rules())

        try:
            rt = RuleType(rule_type)
        except ValueError as exc:
            raise ValueError(
                f"非法规则类型：{rule_type}，可选：cleaning/diagnosis/warning"
            ) from exc

        return list(self._registry.get_rules(rt))

    def get_rule(self, name: str, rule_type: str) -> RuleEntry | None:
        """按名称与类型查询单个规则条目。

        参数:
            name: 规则名称。
            rule_type: 规则类型字符串。

        返回:
            规则条目，未找到返回 None。

        抛出:
            ValueError: 规则类型非法。
        """
        try:
            rt = RuleType(rule_type)
        except ValueError as exc:
            raise ValueError(
                f"非法规则类型：{rule_type}，可选：cleaning/diagnosis/warning"
            ) from exc

        return self._registry.get_rule(name, rt)

    def reload(self) -> dict[str, object]:
        """重新加载所有规则。

        返回:
            重载结果摘要。
        """
        before_count = len(self._registry.get_rules())
        before_version = self._registry.version

        self._registry.reload()

        after_count = len(self._registry.get_rules())
        after_version = self._registry.version

        _LOGGER.info(
            "规则重载完成：%d → %d 条，版本 %s → %s",
            before_count,
            after_count,
            before_version,
            after_version,
        )

        return {
            "before_count": before_count,
            "after_count": after_count,
            "before_version": before_version,
            "after_version": after_version,
            "loaded_at": self._registry.loaded_at.isoformat(),
        }

    def validate(self, entry: RuleEntry) -> list[str]:
        """校验规则条目。

        参数:
            entry: 待校验的规则条目。

        返回:
            问题列表，空列表表示通过。
        """
        return list(self._registry.validate(entry))

    @property
    def loaded_at(self) -> datetime:
        """规则注册表加载时间。"""
        return self._registry.loaded_at

    @property
    def version(self) -> str:
        """规则注册表版本。"""
        return self._registry.version


def create_rule_service(rules_dir: Path) -> RuleService:
    """创建规则服务。

    参数:
        rules_dir: 规则目录。

    返回:
        规则服务实例。
    """
    from nom.adapters.rule_registry import YamlRuleRegistry

    registry = YamlRuleRegistry(rules_dir)
    return RuleService(registry)
