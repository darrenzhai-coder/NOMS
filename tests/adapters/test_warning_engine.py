"""预警引擎适配器的单元测试（F-WARN-01/02、C-DATA-02）。

覆盖：Warning/WarningReport/generate_warnings/acknowledge_warning/resolve_warning/WarningRepository。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nom.adapters.fusion import DiagnosisStatus, Evidence, FusionResult
from nom.adapters.warning_engine import (
    Warning,
    WarningReport,
    WarningStatus,
    WarningType,
    acknowledge_warning,
    generate_warnings,
    resolve_warning,
)
from nom.adapters.warning_repository import WarningRepository
from nom.domain.fault import Severity
from nom.domain.rule import RuleHit
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)


class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


def _make_warning(
    wid: str = "W001", status: WarningStatus = WarningStatus.ACTIVE, eq_id: str = "e1"
) -> Warning:
    return Warning(
        id=wid,
        equipment_id=eq_id,
        fault_mode_code="PUMP_BEARING_WEAR",
        level=Severity.MAJOR,
        type=WarningType.RULE_TRIGGER,
        status=status,
        rule_id="R001",
        rule_version="1.0.0",
        value=85.0,
        threshold=80.0,
        first_seen_at=_NOW,
        last_seen_at=_NOW,
        count=1,
    )


def _make_rule_hit() -> RuleHit:
    return RuleHit(
        rule_id="R001",
        rule_version="1.0.0",
        fault_hint="PUMP_BEARING_WEAR",
        severity=Severity.MAJOR,
        value=85.0,
        threshold=80.0,
        hit_at=_NOW,

    )


def _make_fusion_result() -> FusionResult:
    return FusionResult(
        equipment_id="e1",
        observed_at=_NOW,
        status=DiagnosisStatus.CONFIRMED,
        anomaly_score=0.9,
        fault_mode_code="PUMP_BEARING_WEAR",
        fault_probs=None,
        health_score=50.0,
        evidence=(),
        rule_hits=(),
        model_version="1.0.0",
        feature_version="1.0.0",
        rule_version=None,
        data_source="statistical",
        confidence=0.9,
    )


# ---------------------------------------------------------------------------
# Warning
# ---------------------------------------------------------------------------

class TestWarning:
    def test_construction(self) -> None:
        w = _make_warning()
        assert w.id == "W001"
        assert w.level == Severity.MAJOR
        assert w.type == WarningType.RULE_TRIGGER

    def test_is_active(self) -> None:
        w = _make_warning(status=WarningStatus.ACTIVE)
        assert w.is_active() is True

    def test_is_duplicate(self) -> None:
        w1 = _make_warning("W1", WarningStatus.ACTIVE)
        w2 = _make_warning("W2", WarningStatus.ACTIVE)
        assert w1.is_duplicate(w2) is True

    def test_is_duplicate_different_type(self) -> None:
        w1 = _make_warning("W1", WarningStatus.ACTIVE)
        w2 = Warning(
            id="W2",
            equipment_id="e1",
            fault_mode_code="PUMP_BEARING_WEAR",
            level=Severity.MAJOR,
            type=WarningType.DIAGNOSIS_LINKED,
            status=WarningStatus.ACTIVE,
        )
        assert w1.is_duplicate(w2) is False

    def test_to_payload(self) -> None:
        w = _make_warning()
        p = w.to_payload()
        assert p["id"] == "W001"
        assert p["level"] == "major"


# ---------------------------------------------------------------------------
# WarningReport
# ---------------------------------------------------------------------------

class TestWarningReport:
    def _make_report(self) -> WarningReport:
        w1 = _make_warning("W1", WarningStatus.ACTIVE)
        w2 = _make_warning("W2", WarningStatus.ACKNOWLEDGED)
        return WarningReport.build((w1, w2))

    def test_counts(self) -> None:
        r = self._make_report()
        assert r.active_count == 1
        assert r.acknowledged_count == 1
        assert r.resolved_count == 0

    def test_filter_by_equipment(self) -> None:
        r = self._make_report()
        eq = r.filter_by_equipment("e1")
        assert len(eq) == 2

    def test_filter_active(self) -> None:
        r = self._make_report()
        active = r.filter_active()
        assert len(active) == 1
        assert active[0].status == WarningStatus.ACTIVE

    def test_size(self) -> None:
        r = self._make_report()
        assert r.size() == 2


# ---------------------------------------------------------------------------
# generate_warnings
# ---------------------------------------------------------------------------

class TestGenerateWarnings:
    def test_new_warning(self) -> None:
        hit = _make_rule_hit()
        report = generate_warnings((hit,), (), (), cooldown_seconds=3600)
        assert report.size() == 1
        assert report.active_count == 1

    def test_duplicate_warning_updates_count(self) -> None:
        # 现有预警的 equipment_id 必须与新预警匹配
        existing = (_make_warning("W001", WarningStatus.ACTIVE, eq_id="unknown"),)
        hit = _make_rule_hit()
        report = generate_warnings((hit,), (), existing)
        assert report.size() == 1
        # 由于 RuleHit 不带 equipment_id，新预警的 equipment_id 为 "unknown"
        # 与现有预警匹配，count 应更新为 2
        assert report.warnings[0].count == 2

    def test_diagnosis_linked(self) -> None:
        fusion = _make_fusion_result()
        report = generate_warnings((), (fusion,), ())
        assert report.size() == 1
        assert report.warnings[0].type == WarningType.DIAGNOSIS_LINKED

    def test_empty_input(self) -> None:
        report = generate_warnings((), (), ())
        assert report.size() == 0


# ---------------------------------------------------------------------------
# acknowledge_warning / resolve_warning
# ---------------------------------------------------------------------------

class TestAcknowledgeResolve:
    def test_acknowledge(self) -> None:
        w = _make_warning()
        ack = acknowledge_warning(w, "operator1", "已知悉")
        assert ack.status == WarningStatus.ACKNOWLEDGED
        assert ack.handled_by == "operator1"
        assert ack.handle_note == "已知悉"

    def test_resolve(self) -> None:
        w = _make_warning()
        resolved = resolve_warning(w, "operator1", "已修复")
        assert resolved.status == WarningStatus.RESOLVED

    def test_immutable(self) -> None:
        w = _make_warning()
        ack = acknowledge_warning(w, "op", "note")
        assert w.status == WarningStatus.ACTIVE  # 原实例不变
        assert ack.status == WarningStatus.ACKNOWLEDGED


# ---------------------------------------------------------------------------
# WarningRepository
# ---------------------------------------------------------------------------

class TestWarningRepository:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        return tmp_path / "test.db"

    def _init_db(self, db_path: Path) -> None:
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warning (
                    id TEXT PRIMARY KEY,
                    equipment_id TEXT NOT NULL,
                    fault_mode_code TEXT NOT NULL,
                    level TEXT NOT NULL,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    rule_id TEXT,
                    rule_version TEXT,
                    value REAL,
                    threshold REAL,
                    first_seen_at TEXT,
                    last_seen_at TEXT,
                    handled_by TEXT,
                    handled_at TEXT,
                    handle_note TEXT,
                    count INTEGER DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def test_save_and_get(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = WarningRepository(db_path, _FixedClock(_NOW))
        w = _make_warning()
        repo.save(w)
        retrieved = repo.get("W001")
        assert retrieved is not None
        assert retrieved.id == "W001"

    def test_get_active(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = WarningRepository(db_path, _FixedClock(_NOW))
        w = _make_warning()
        repo.save(w)
        active = repo.get_active()
        assert len(active) == 1

    def test_get_by_equipment(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = WarningRepository(db_path, _FixedClock(_NOW))
        w = _make_warning()
        repo.save(w)
        eq = repo.get_by_equipment("e1")
        assert len(eq) == 1

    def test_acknowledge(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = WarningRepository(db_path, _FixedClock(_NOW))
        w = _make_warning()
        repo.save(w)
        ack = repo.acknowledge("W001", "op", "note")
        assert ack is not None
        assert ack.status == WarningStatus.ACKNOWLEDGED

    def test_resolve(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = WarningRepository(db_path, _FixedClock(_NOW))
        w = _make_warning()
        repo.save(w)
        resolved = repo.resolve("W001", "op", "done")
        assert resolved is not None
        assert resolved.status == WarningStatus.RESOLVED

    def test_get_stats(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = WarningRepository(db_path, _FixedClock(_NOW))
        w = _make_warning()
        repo.save(w)
        stats = repo.get_stats()
        assert isinstance(stats, dict)