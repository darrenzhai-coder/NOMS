"""领域层：故障分类法 v1 骨架（C-DOM-02/09、F-DIAG-01/02/03）。

本模块定义故障模式值对象与目录（单一数据源，C-DOM-02）。所有故障模式、
症状、原因、处置必须来自 YAML 数据，**禁止代码字面量**（C-DOM-03/05/09）；
新增故障模式只能加数据，不能改本层代码（C-DOM-09）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol

__all__ = [
    "Severity",
    "FaultMode",
    "FaultModeCatalog",
]


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------

class Severity(StrEnum):
    """故障严重程度。"""

    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    INFO = "info"


# ---------------------------------------------------------------------------
# 故障模式值对象
# ---------------------------------------------------------------------------

_ASCII_CODE_RE = re.compile(r"^[A-Z_][A-Z0-9_]{0,31}$")


@dataclass(frozen=True, slots=True)
class FaultMode:
    """故障模式（与文档 §4.2 ``fault_mode`` 表字段一致）。

    单一数据源（C-DOM-02）：所有字段来自 YAML 数据，禁止代码字面量。
    """

    code: str
    name_zh: str
    applicable_categories: frozenset[str]
    symptoms: tuple[str, ...]
    causes: tuple[str, ...]
    actions: tuple[str, ...]
    severity: Severity
    kb_refs: tuple[str, ...] = ()
    fmea_ref: str | None = None

    def __post_init__(self) -> None:
        # 仅做最轻量格式校验；业务完整性校验由 validate_catalog 统一执行
        if not self.code:
            raise ValueError("code 不能为空")
        if not self.name_zh:
            raise ValueError("name_zh 不能为空")

    def matches_symptom(self, query: str) -> bool:
        """子串匹配症状（不区分大小写）。"""
        q = query.lower()
        return any(q in s.lower() for s in self.symptoms)

    def matches_category(self, cat: str) -> bool:
        """是否适用于某设备分类。"""
        return cat in self.applicable_categories


# ---------------------------------------------------------------------------
# 目录值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class FaultModeCatalog:
    """故障模式目录（不可变，按 code 索引）。"""

    version: str
    generated_at: datetime
    modes: tuple[FaultMode, ...]
    _by_code: dict[str, FaultMode] = field(default_factory=dict)

    def __post_init__(self) -> None:
        by_code: dict[str, FaultMode] = {}
        for m in self.modes:

            by_code[m.code] = m
        # 直接写入 frozen dataclass 的私有字段
        object.__setattr__(self, "_by_code", by_code)

    def get(self, code: str) -> FaultMode | None:
        """按 code 查找，未找到返回 None。"""
        return self._by_code.get(code)

    def filter_by_category(self, cat: str) -> tuple[FaultMode, ...]:
        """返回适用于某设备分类的所有故障模式。"""
        return tuple(m for m in self.modes if m.matches_category(cat))

    def all_codes(self) -> tuple[str, ...]:
        """返回所有 code。"""
        return tuple(m.code for m in self.modes)

    def size(self) -> int:
        """目录大小。"""
        return len(self.modes)

    @classmethod
    def empty(cls) -> FaultModeCatalog:
        """空目录（TBD-06 未签署时的占位）。"""
        return cls(
            version="0.0.0-placeholder",
            generated_at=datetime.now(),
            modes=(),
        )