"""分级保留策略与清理服务的单元测试（ADR-0018）。"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nom.application.audit_service import AuditService
from nom.application.retention_service import RetentionService
from nom.domain.audit import AuditAction, AuditRecord
from nom.domain.retention import (
    DataTier,
    RetentionPolicy,
    build_cutoffs,
    validate_retention_days,
)

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)


class _FixedClock:
    def now_utc(self) -> datetime:
        return _NOW


class _FakeRepo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, DataTier, str]] = []

    def count_expired(self, tier: DataTier, cutoff_iso: str) -> int:
        self.calls.append(("count", tier, cutoff_iso))
        return 2 if tier is not DataTier.AUDIT else 0

    def purge_expired(self, tier: DataTier, cutoff_iso: str) -> int:
        self.calls.append(("purge", tier, cutoff_iso))
        return 2 if tier is not DataTier.AUDIT else 0

    def usage_bytes(self) -> int:
        return 0


class _FakeAuditWriter:
    def __init__(self) -> None:
        self.records: list[AuditRecord] = []

    def append(self, record: AuditRecord) -> int:
        self.records.append(record)
        return len(self.records)


def test_default_policy_is_540_days_and_audit_is_permanent() -> None:
    policy = RetentionPolicy()
    assert policy.time_series_days == 540
    assert policy.audit_days == 0


def test_policy_rejects_zero_for_deletable_tiers() -> None:
    with pytest.raises(ValueError):
        RetentionPolicy(structured_days=0)


def test_policy_rejects_negative_days() -> None:
    with pytest.raises(ValueError):
        RetentionPolicy(unstructured_days=-1)


def test_cutoffs_are_computed_per_tier() -> None:
    policy = RetentionPolicy(time_series_days=10, structured_days=20, unstructured_days=30)
    cutoffs = {item.tier: item for item in build_cutoffs(policy, _NOW)}
    assert cutoffs[DataTier.TIME_SERIES].cutoff.isoformat() == "2026-10-31T12:00:00+00:00"
    assert cutoffs[DataTier.STRUCTURED].cutoff.isoformat() == "2026-10-21T12:00:00+00:00"
    assert cutoffs[DataTier.AUDIT].cutoff == datetime(1970, 1, 1, tzinfo=UTC)


def test_build_cutoffs_requires_timezone() -> None:
    with pytest.raises(ValueError):
        build_cutoffs(RetentionPolicy(), datetime(2026, 1, 1))


def test_validate_retention_days_rejects_below_refueling_cycle() -> None:
    message = validate_retention_days(90, 540)
    assert message is not None
    assert "低于换料周期" in message
    assert validate_retention_days(540, 540) is None


def test_run_purges_and_writes_audit() -> None:
    repo = _FakeRepo()
    writer = _FakeAuditWriter()
    service = RetentionService(
        repo,
        RetentionPolicy(),
        clock=_FixedClock(),
        audit=AuditService(writer=writer, clock=_FixedClock()),
    )
    result = service.run(actor="cli", role="system")
    assert result.removed_total == 6  # 3 个可删分级 × 2
    assert result.audit_written is True
    assert writer.records[0].action == AuditAction.RETENTION_CLEANUP.value


def test_dry_run_does_not_delete_or_audit() -> None:
    repo = _FakeRepo()
    writer = _FakeAuditWriter()
    service = RetentionService(
        repo,
        RetentionPolicy(),
        clock=_FixedClock(),
        audit=AuditService(writer=writer, clock=_FixedClock()),
    )
    result = service.run(dry_run=True)
    assert result.removed_total == 0
    assert result.audit_written is False
    assert all(call[0] == "count" for call in repo.calls)
    assert writer.records == []


def test_audit_tier_is_never_purged() -> None:
    repo = _FakeRepo()
    service = RetentionService(repo, RetentionPolicy(), clock=_FixedClock())
    result = service.run()
    audit_entry = next(item for item in result.tiers if item.tier is DataTier.AUDIT)
    assert audit_entry.removed == 0
    assert audit_entry.planned == 0
