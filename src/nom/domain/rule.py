"""领域层：规则引擎值对象与命中判据（F-WARN-01、C-DOM-03/04、C-DATA-02）。

本模块定义规则条件、规则、命中结果与规则集值对象。所有规则、阈值、
系数、权重一律来自 YAML 配置，**禁止代码字面量**（C-DOM-03/05/09）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from nom.domain.fault import Severity

__all__ = [
    "RuleWhen",
    "RuleCondition",
    "Rule",
    "RuleHit",
    "RuleSet",
]


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------

class RuleWhen(StrEnum):
    """规则触发条件类型。"""

    ON_ABOVE = "on_above"
    ON_BELOW = "on_below"
    ON_RANGE = "on_range"
    ON_CHANGE = "on_change"


# ---------------------------------------------------------------------------
# 规则条件值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class RuleCondition:
    """规则条件（不可变）。

    校验：ON_RANGE 时 range_min < range_max 且非 None；
    window_seconds 如果给出必须 > 0。
    """

    metric: str
    when: RuleWhen
    threshold: float = 0.0
    range_min: float | None = None
    range_max: float | None = None
    window_seconds: int | None = None

    def __post_init__(self) -> None:
        if self.when == RuleWhen.ON_RANGE:
            if self.range_min is None or self.range_max is None:
                raise ValueError("ON_RANGE 条件必须提供 range_min / range_max")
            if self.range_min >= self.range_max:
                raise ValueError(
                    f"range_min({self.range_min}) 必须 < range_max({self.range_max})"
                )
        if self.window_seconds is not None and self.window_seconds <= 0:
            raise ValueError("window_seconds 如果给出必须 > 0")


# ---------------------------------------------------------------------------
# 规则值对象
# ---------------------------------------------------------------------------

_SHA256_RE = __import__("re").compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class Rule:
    """规则（与文档 §4.2 ``rule`` 表字段一致）。

    C-DATA-02：``version`` + ``content_sha256`` 构成规则版本链。
    """

    id: str
    version: str
    content_sha256: str
    condition: RuleCondition
    fault_hint: str
    severity: Severity
    sustain_seconds: int = 0
    cooldown_seconds: int = 0
    enabled: bool = True
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("rule.id 不能为空")
        if not self.version:
            raise ValueError("rule.version 不能为空")
        if not _SHA256_RE.match(self.content_sha256):
            raise ValueError("content_sha256 必须为 64 位十六进制")
        if not self.fault_hint:
            raise ValueError("fault_hint 不能为空")
        if self.sustain_seconds < 0:
            raise ValueError("sustain_seconds 必须 >= 0")
        if self.cooldown_seconds < 0:
            raise ValueError("cooldown_seconds 必须 >= 0")

    def is_satisfied(self, value: float, window_duration_seconds: float) -> bool:
        """检查规则条件是否满足。

        - 校验 ``window_duration_seconds >= sustain_seconds``，否则返回 False。
        - NaN 值返回 False。
        - 不抛异常。
        """
        if math.isnan(value):
            return False
        if window_duration_seconds < self.sustain_seconds:
            return False
        cond = self.condition
        when = cond.when
        if when == RuleWhen.ON_ABOVE:
            return value > cond.threshold
        if when == RuleWhen.ON_BELOW:
            return value < cond.threshold
        if when == RuleWhen.ON_RANGE:
            return cond.range_min <= value <= cond.range_max  # type: ignore[operator]
        if when == RuleWhen.ON_CHANGE:
            # ON_CHANGE 占位：返回 False，由下游检测模块实现
            return False
        return False

    @classmethod
    def noop(cls) -> Rule:
        """返回一条空规则（占位用，enabled=False）。"""
        return cls(
            id="noop",
            version="0.0.0",
            content_sha256="0" * 64,
            condition=RuleCondition(metric="", when=RuleWhen.ON_ABOVE),
            fault_hint="_HOLD_NOOP",
            severity=Severity.INFO,
            enabled=False,
        )


# ---------------------------------------------------------------------------
# 命中结果值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class RuleHit:
    """规则命中结果（不可变）。"""

    rule_id: str
    rule_version: str
    fault_hint: str
    severity: Severity
    value: float
    threshold: float
    hit_at: datetime


# ---------------------------------------------------------------------------
# 规则集值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class RuleSet:
    """规则集（不可变，按 id 索引）。"""

    version: str
    generated_at: datetime
    rules: tuple[Rule, ...]
    _by_id: dict[str, Rule] = field(default_factory=dict)

    def __post_init__(self) -> None:
        by_id: dict[str, Rule] = {}
        for r in self.rules:
            by_id[r.id] = r
        object.__setattr__(self, "_by_id", by_id)

    def get(self, rule_id: str) -> Rule | None:
        """按 id 查找，未找到返回 None。"""
        return self._by_id.get(rule_id)

    def filter_by_fault_hint(self, code: str) -> tuple[Rule, ...]:
        """返回引用某故障模式的所有规则。"""
        return tuple(r for r in self.rules if r.fault_hint == code)

    def enabled_rules(self) -> tuple[Rule, ...]:
        """返回所有已启用的规则。"""
        return tuple(r for r in self.rules if r.enabled)

    def all_ids(self) -> tuple[str, ...]:
        """返回所有规则 id。"""
        return tuple(r.id for r in self.rules)

    def size(self) -> int:
        """规则集大小。"""
        return len(self.rules)

    @classmethod
    def empty(cls) -> RuleSet:
        """空规则集（占位用）。"""
        return cls(version="0.0.0-placeholder", generated_at=datetime.now(), rules=())