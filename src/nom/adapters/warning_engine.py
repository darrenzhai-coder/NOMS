"""预警引擎适配器（F-WARN-01/02、C-DATA-02）。

预警自动生成（规则 + 诊断联动 + 去重）+ sustain/cooldown + 处理留痕。
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from pathlib import Path

from nom.adapters.fusion import Evidence, FusionResult
from nom.domain.fault import Severity
from nom.domain.rule import RuleHit
from nom.ports.clock import Clock

__all__ = [
    "WarningStatus",
    "WarningType",
    "Warning",
    "WarningReport",
    "generate_warnings",
    "acknowledge_warning",
    "resolve_warning",
    "WarningRepository",
]


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------

class WarningStatus(StrEnum):
    """预警状态。"""

    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    EXPIRED = "expired"


class WarningType(StrEnum):
    """预警来源。"""

    RULE_TRIGGER = "rule_trigger"
    DIAGNOSIS_LINKED = "diagnosis_linked"
    QUALITY_GATE = "quality_gate"


# ---------------------------------------------------------------------------
# 值对象：预警
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Warning:
    """预警（不可变）。"""

    id: str
    equipment_id: str
    fault_mode_code: str
    level: Severity
    type: WarningType
    status: WarningStatus
    rule_id: str | None = None
    rule_version: str | None = None
    value: float = 0.0
    threshold: float = 0.0
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    handled_by: str | None = None
    handled_at: datetime | None = None
    handle_note: str | None = None
    count: int = 1

    def is_active(self) -> bool:
        return self.status == WarningStatus.ACTIVE

    def is_duplicate(self, other: Warning) -> bool:
        """equipment_id + fault_mode_code + type + status=ACTIVE 相同即为重复。"""
        return (
            self.equipment_id == other.equipment_id
            and self.fault_mode_code == other.fault_mode_code
            and self.type == other.type
            and self.status == WarningStatus.ACTIVE
            and other.status == WarningStatus.ACTIVE
        )

    def to_payload(self) -> dict[str, object]:
        return {
            "id": self.id,
            "equipment_id": self.equipment_id,
            "fault_mode_code": self.fault_mode_code,
            "level": self.level.value,
            "type": self.type.value,
            "status": self.status.value,
            "rule_id": self.rule_id,
            "rule_version": self.rule_version,
            "value": self.value,
            "threshold": self.threshold,
            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
            "handled_by": self.handled_by,
            "handled_at": self.handled_at.isoformat() if self.handled_at else None,
            "handle_note": self.handle_note,
            "count": self.count,
        }


# ---------------------------------------------------------------------------
# 值对象：预警报告
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class WarningReport:
    """预警报告（不可变）。"""

    generated_at: datetime
    warnings: tuple[Warning, ...]
    active_count: int
    acknowledged_count: int
    resolved_count: int

    @classmethod
    def build(cls, warnings: tuple[Warning, ...]) -> WarningReport:
        active = sum(1 for w in warnings if w.status == WarningStatus.ACTIVE)
        ack = sum(1 for w in warnings if w.status == WarningStatus.ACKNOWLEDGED)
        resolved = sum(1 for w in warnings if w.status == WarningStatus.RESOLVED)
        return cls(
            generated_at=datetime.now(),
            warnings=warnings,
            active_count=active,
            acknowledged_count=ack,
            resolved_count=resolved,
        )

    def filter_by_equipment(self, eq_id: str) -> tuple[Warning, ...]:
        return tuple(w for w in self.warnings if w.equipment_id == eq_id)

    def filter_active(self) -> tuple[Warning, ...]:
        return tuple(w for w in self.warnings if w.is_active())

    def filter_by_level(self, level: Severity) -> tuple[Warning, ...]:
        return tuple(w for w in self.warnings if w.level == level)

    def size(self) -> int:
        return len(self.warnings)


# ---------------------------------------------------------------------------
# 预警生成
# ---------------------------------------------------------------------------

def generate_warnings(
    rule_hits: tuple[RuleHit, ...],
    diagnosis_results: tuple[FusionResult, ...],
    existing_warnings: tuple[Warning, ...],
    cooldown_seconds: int = 3600,
) -> WarningReport:
    """生成预警（含去重）。

    - 对每个 RuleHit：检查 existing_warnings 中是否有重复
      - 有重复：更新 last_seen_at、count+1，如果超过 cooldown 则重置为 ACTIVE
      - 无重复：创建新 Warning（status=ACTIVE）
    - 对每个 FusionResult（status=CONFIRMED）：创建 DIAGNOSIS_LINKED 预警
    - 返回 WarningReport（含新增 + 更新）
    """
    warnings: list[Warning] = []
    now = datetime.now()

    # 处理 RuleHit
    for hit in rule_hits:
        new_w = Warning(
            id=f"W_{hit.rule_id}_{now.timestamp():.0f}",
            equipment_id="unknown",
            fault_mode_code=hit.fault_hint,
            level=hit.severity,
            type=WarningType.RULE_TRIGGER,
            status=WarningStatus.ACTIVE,
            rule_id=hit.rule_id,
            rule_version=hit.rule_version,
            value=hit.value,
            threshold=hit.threshold,
            first_seen_at=now,
            last_seen_at=now,
            count=1,
        )

        # 检查重复
        duplicate_found = False
        for existing in existing_warnings:
            if new_w.is_duplicate(existing):
                duplicate_found = True
                # 更新 last_seen_at、count+1
                count = existing.count + 1
                # 检查 cooldown
                if existing.last_seen_at:
                    # 统一转为 UTC 时区
                    last_seen = existing.last_seen_at
                    if last_seen.tzinfo is None:
                        last_seen = last_seen.replace(tzinfo=timezone.utc)
                    if now.tzinfo is None:
                        now_utc = now.replace(tzinfo=timezone.utc)
                    else:
                        now_utc = now
                    if (now_utc - last_seen).total_seconds() > cooldown_seconds:
                        status = WarningStatus.ACTIVE
                    else:
                        status = existing.status
                else:
                    status = existing.status
                updated = Warning(
                    id=existing.id,
                    equipment_id=existing.equipment_id,
                    fault_mode_code=existing.fault_mode_code,
                    level=existing.level,
                    type=existing.type,
                    status=status,
                    rule_id=existing.rule_id,
                    rule_version=existing.rule_version,
                    value=hit.value,
                    threshold=existing.threshold,
                    first_seen_at=existing.first_seen_at or now,
                    last_seen_at=now,
                    handled_by=existing.handled_by,
                    handled_at=existing.handled_at,
                    handle_note=existing.handle_note,
                    count=count,
                )
                warnings.append(updated)
                break

        if not duplicate_found:
            warnings.append(new_w)

    # 处理 FusionResult（DIAGNOSIS_LINKED）
    for result in diagnosis_results:
        if result.status.value == "confirmed":
            w = Warning(
                id=f"D_{result.equipment_id}_{now.timestamp():.0f}",
                equipment_id=result.equipment_id,
                fault_mode_code=result.fault_mode_code or "unknown",
                level=Severity.MAJOR,
                type=WarningType.DIAGNOSIS_LINKED,
                status=WarningStatus.ACTIVE,
                value=result.anomaly_score,
                threshold=0.8,
                first_seen_at=result.observed_at,
                last_seen_at=result.observed_at,
                count=1,
            )
            warnings.append(w)

    return WarningReport.build(tuple(warnings))


# ---------------------------------------------------------------------------
# 预警确认/解决
# ---------------------------------------------------------------------------

def acknowledge_warning(
    warning: Warning, handled_by: str, note: str
) -> Warning:
    """确认预警（返回新实例，status=ACKNOWLEDGED）。"""
    return Warning(
        id=warning.id,
        equipment_id=warning.equipment_id,
        fault_mode_code=warning.fault_mode_code,
        level=warning.level,
        type=warning.type,
        status=WarningStatus.ACKNOWLEDGED,
        rule_id=warning.rule_id,
        rule_version=warning.rule_version,
        value=warning.value,
        threshold=warning.threshold,
        first_seen_at=warning.first_seen_at,
        last_seen_at=warning.last_seen_at,
        handled_by=handled_by,
        handled_at=datetime.now(),
        handle_note=note,
        count=warning.count,
    )


def resolve_warning(warning: Warning, handled_by: str, note: str) -> Warning:
    """解决预警（返回新实例，status=RESOLVED）。"""
    return Warning(
        id=warning.id,
        equipment_id=warning.equipment_id,
        fault_mode_code=warning.fault_mode_code,
        level=warning.level,
        type=warning.type,
        status=WarningStatus.RESOLVED,
        rule_id=warning.rule_id,
        rule_version=warning.rule_version,
        value=warning.value,
        threshold=warning.threshold,
        first_seen_at=warning.first_seen_at,
        last_seen_at=warning.last_seen_at,
        handled_by=handled_by,
        handled_at=datetime.now(),
        handle_note=note,
        count=warning.count,
    )
