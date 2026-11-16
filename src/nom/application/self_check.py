"""启动自检的纯逻辑（``--check`` 与 ``/api/health`` 共用，C-OBS-07）。

本模块只接收已经探测好的结果并做汇总，不执行 I/O，便于单元测试。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

__all__ = ["CHECK_ORDER", "CheckItem", "CheckReport", "summarize"]

#: 固定输出顺序，保证命令行与 health 结果逐项一致。
CHECK_ORDER: tuple[str, ...] = (
    "config",
    "data_dir",
    "disk_space",
    "fs_type",
    "db",
    "models",
    "assets",
    "port",
    "locale",
    "glibc",
    "case_sensitivity",
    "time_source",
    "capacity",
)


@dataclass(frozen=True, slots=True)
class CheckItem:
    """单项自检结果。"""

    name: str
    ok: bool
    detail: str


@dataclass(frozen=True, slots=True)
class CheckReport:
    """自检汇总报告。"""

    items: tuple[CheckItem, ...]

    @property
    def ok(self) -> bool:
        """全部检查项通过时返回 True。"""
        return all(item.ok for item in self.items)

    @property
    def failures(self) -> tuple[CheckItem, ...]:
        """返回未通过的检查项。"""
        return tuple(item for item in self.items if not item.ok)

    def as_dict(self) -> dict[str, object]:
        """转为可序列化结构（供 ``/api/health`` 与 JSON 日志使用）。"""
        return {
            "ok": self.ok,
            "items": [
                {"name": item.name, "ok": item.ok, "detail": item.detail} for item in self.items
            ],
        }

    def find(self, name: str) -> CheckItem | None:
        """按名称查找检查项，不存在时返回 ``None``。"""
        return next((item for item in self.items if item.name == name), None)


def summarize(items: Iterable[CheckItem]) -> CheckReport:
    """按固定顺序汇总检查项，保证 ``--check`` 与 health 输出一致。"""
    order = {name: index for index, name in enumerate(CHECK_ORDER)}
    ordered = sorted(items, key=lambda item: order.get(item.name, len(order)))
    return CheckReport(items=tuple(ordered))
