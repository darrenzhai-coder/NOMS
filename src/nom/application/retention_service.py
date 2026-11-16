"""分级保留清理应用服务（ADR-0018、GB/T 46129 7.4.2.7）。

计算各级 cutoff、调用清理端口并在删除发生时写审计。
自检不得调用本服务的 ``run``（C-ARCH-16）。
"""

from __future__ import annotations

from dataclasses import dataclass

from nom.application.audit_service import AuditService
from nom.domain.audit import AuditAction
from nom.domain.retention import (
    DataTier,
    RetentionCutoff,
    RetentionPolicy,
    build_cutoffs,
)
from nom.ports.clock import Clock
from nom.ports.retention import RetentionRepository

__all__ = ["RetentionRunResult", "RetentionService", "TierResult"]


@dataclass(frozen=True, slots=True)
class TierResult:
    """单个分级的清理结果。"""

    tier: DataTier
    retention_days: int
    cutoff: str
    planned: int
    removed: int

    def to_dict(self) -> dict[str, object]:
        """序列化为 JSON 友好结构。"""
        return {
            "tier": self.tier.value,
            "label": self.tier.label,
            "retention_days": self.retention_days,
            "cutoff": self.cutoff,
            "planned": self.planned,
            "removed": self.removed,
        }


@dataclass(frozen=True, slots=True)
class RetentionRunResult:
    """一次清理任务的汇总。"""

    dry_run: bool
    tiers: tuple[TierResult, ...]
    audit_written: bool = False

    @property
    def removed_total(self) -> int:
        """删除对象总数。"""
        return sum(item.removed for item in self.tiers)

    def to_dict(self) -> dict[str, object]:
        """序列化为 JSON 友好结构。"""
        return {
            "dry_run": self.dry_run,
            "removed_total": self.removed_total,
            "audit_written": self.audit_written,
            "tiers": [item.to_dict() for item in self.tiers],
        }


class RetentionService:
    """分级保留清理服务。"""

    __slots__ = ("_repo", "_policy", "_clock", "_audit")

    def __init__(
        self,
        repository: RetentionRepository,
        policy: RetentionPolicy,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        self._repo = repository
        self._policy = policy
        self._clock = clock
        self._audit = audit

    def plan(self) -> tuple[RetentionCutoff, ...]:
        """返回本次各级 cutoff（只读）。"""
        return build_cutoffs(self._policy, self._clock.now_utc())

    def run(
        self,
        *,
        dry_run: bool = False,
        actor: str = "system",
        role: str = "system",
    ) -> RetentionRunResult:
        """执行清理；``dry_run`` 时只统计不删除。"""
        results: list[TierResult] = []
        for cutoff in self.plan():
            cutoff_iso = cutoff.cutoff.isoformat()
            planned = self._repo.count_expired(cutoff.tier, cutoff_iso)
            removed = 0 if dry_run else self._repo.purge_expired(cutoff.tier, cutoff_iso)
            results.append(
                TierResult(
                    tier=cutoff.tier,
                    retention_days=cutoff.retention_days,
                    cutoff=cutoff_iso,
                    planned=planned,
                    removed=removed,
                )
            )

        audit_written = False
        if not dry_run and self._audit is not None:
            self._audit.record(
                action=AuditAction.RETENTION_CLEANUP,
                actor=actor,
                role=role,
                target_type="retention",
                target_id="all",
                detail_json=_audit_detail(results),
            )
            audit_written = True
        return RetentionRunResult(
            dry_run=dry_run, tiers=tuple(results), audit_written=audit_written
        )


def _audit_detail(results: list[TierResult]) -> str:
    """构造不含敏感信息的审计详情 JSON。"""
    import json

    return json.dumps(
        {
            "tiers": [
                {
                    "tier": item.tier.value,
                    "retention_days": item.retention_days,
                    "removed": item.removed,
                }
                for item in results
            ]
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
