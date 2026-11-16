"""预警仓储扩展单元测试（F-WARN-02）。

覆盖：WarningSummary / WarningClassification / WarningEvaluation / WarningRepositoryExt。
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from nom.adapters.warning_engine import WarningStatus, WarningType
from nom.adapters.warning_repository_ext import WarningRepositoryExt
from nom.adapters.warning_types import (
    EvaluationMetrics,
    SummaryBucket,
    WarningClassification,
    WarningEvaluation,
    WarningSummary,
)
from nom.domain.fault import Severity
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 7, 12, 0, 0, tzinfo=UTC)


class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


def _init_db(db_path: Path) -> None:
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
            """,
        )
        conn.commit()
    finally:
        conn.close()


def _insert_warning(
    db_path: Path,
    wid: str,
    eq_id: str,
    fault_code: str,
    level: Severity,
    status: WarningStatus,
    last_seen: datetime,
    handled_at: datetime | None = None,
    handle_note: str | None = None,
    rule_version: str | None = None,
) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO warning (
                id, equipment_id, fault_mode_code, level, type, status,
                last_seen_at, handled_at, handle_note, rule_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                wid,
                eq_id,
                fault_code,
                level.value,
                WarningType.RULE_TRIGGER.value,
                status.value,
                last_seen.isoformat(),
                handled_at.isoformat() if handled_at else None,
                handle_note,
                rule_version,
            ),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# WarningSummary
# ---------------------------------------------------------------------------


class TestWarningSummary:
    def test_empty(self) -> None:
        s = WarningSummary.empty(_NOW, SummaryBucket.DAILY, "equipment")
        assert s.bucket == SummaryBucket.DAILY
        assert s.dimension == "equipment"
        assert len(s.rows) == 0

    def test_build_summary(self) -> None:
        rows = (
            ("e1", "2026-11-07", "active", 5),
            ("e1", "2026-11-07", "resolved", 3),
            ("e2", "2026-11-07", "active", 2),
        )
        s = WarningRepositoryExt._build_summary("equipment", SummaryBucket.DAILY, rows, _NOW)
        assert len(s.rows) == 2
        e1 = next(r for r in s.rows if r.dimension == "e1")
        assert e1.active_count == 5
        assert e1.resolved_count == 3
        assert e1.total_count == 8


# ---------------------------------------------------------------------------
# WarningClassification
# ---------------------------------------------------------------------------


class TestWarningClassification:
    def test_empty(self) -> None:
        c = WarningClassification.empty(_NOW, "severity")
        assert c.category_by == "severity"
        assert len(c.rows) == 0

    def test_build_classification(self) -> None:
        rows = (
            ("major", "active", 5),
            ("major", "resolved", 3),
            ("minor", "active", 2),
        )
        c = WarningRepositoryExt._build_classification("severity", rows, _NOW)
        assert len(c.rows) == 2
        major = next(r for r in c.rows if r.category_value == "major")
        assert major.count == 8
        assert major.active_count == 5


# ---------------------------------------------------------------------------
# WarningEvaluation
# ---------------------------------------------------------------------------


class TestWarningEvaluation:
    def test_empty(self) -> None:
        e = WarningEvaluation.empty(_NOW)
        assert e.metrics.accuracy == 0.0
        assert e.metrics.precision == 0.0
        assert e.metrics.recall == 0.0

    def test_precision_recall(self) -> None:

        m = EvaluationMetrics(
            valid_resolutions=8,
            false_positives=2,
            false_negatives=1,
        )
        assert m.precision == pytest.approx(0.8)
        assert m.recall == pytest.approx(0.8889, abs=0.001)


# ---------------------------------------------------------------------------
# WarningRepositoryExt
# ---------------------------------------------------------------------------


class TestWarningRepositoryExt:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        return tmp_path / "test.db"

    @pytest.fixture
    def repo(self, db_path: Path) -> WarningRepositoryExt:
        _init_db(db_path)
        return WarningRepositoryExt(db_path, _FixedClock(_NOW))

    def test_summarize_by_dimension_empty(self, repo: WarningRepositoryExt) -> None:
        s = repo.summarize_by_dimension("equipment", SummaryBucket.DAILY, hours_back=1)
        assert len(s.rows) == 0

    def test_summarize_by_dimension_invalid(self, repo: WarningRepositoryExt) -> None:
        with pytest.raises(ValueError, match="dimension 必须为"):
            repo.summarize_by_dimension("invalid", SummaryBucket.DAILY)

    def test_summarize_by_dimension_equipment(
        self, repo: WarningRepositoryExt, db_path: Path
    ) -> None:
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, _NOW
        )
        _insert_warning(
            db_path,
            "W2",
            "e1",
            "PUMP_BEARING",
            Severity.MAJOR,
            WarningStatus.RESOLVED,
            _NOW,
            handled_at=_NOW,
            handle_note="已处理",
        )
        s = repo.summarize_by_dimension("equipment", SummaryBucket.DAILY, hours_back=168)
        assert len(s.rows) == 1
        row = s.rows[0]
        assert row.dimension == "e1"
        assert row.active_count == 1
        assert row.resolved_count == 1

    def test_summarize_by_fault_mode(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, _NOW
        )
        _insert_warning(
            db_path, "W2", "e2", "VALVE_LEAK", Severity.MINOR, WarningStatus.ACTIVE, _NOW
        )
        s = repo.summarize_by_dimension("fault_mode", SummaryBucket.DAILY, hours_back=168)
        assert len(s.rows) == 2
        codes = {r.dimension for r in s.rows}
        assert "PUMP_BEARING" in codes
        assert "VALVE_LEAK" in codes

    def test_summarize_by_level(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.CRITICAL, WarningStatus.ACTIVE, _NOW
        )
        _insert_warning(
            db_path, "W2", "e2", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, _NOW
        )
        s = repo.summarize_by_dimension("level", SummaryBucket.DAILY, hours_back=168)
        assert len(s.rows) == 2

    def test_classify_by_severity(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, _NOW
        )
        _insert_warning(
            db_path, "W2", "e2", "VALVE_LEAK", Severity.MINOR, WarningStatus.ACTIVE, _NOW
        )
        c = repo.classify_by("severity")
        assert len(c.rows) == 2
        major = next(r for r in c.rows if r.category_value == "major")
        assert major.count == 1

    def test_classify_by_type(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, _NOW
        )
        c = repo.classify_by("type")
        assert len(c.rows) == 1
        assert c.rows[0].category_value == "rule_trigger"

    def test_classify_by_status(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, _NOW
        )
        _insert_warning(
            db_path,
            "W2",
            "e2",
            "VALVE_LEAK",
            Severity.MAJOR,
            WarningStatus.RESOLVED,
            _NOW,
            handled_at=_NOW,
            handle_note="done",
        )
        c = repo.classify_by("status")
        assert len(c.rows) == 2

    def test_classify_by_invalid(self, repo: WarningRepositoryExt) -> None:
        with pytest.raises(ValueError, match="category_by 必须为"):
            repo.classify_by("invalid")

    def test_evaluate_empty(self, repo: WarningRepositoryExt) -> None:
        e = repo.evaluate()
        assert e.metrics.total_warnings == 0
        assert e.metrics.accuracy == 0.0

    def test_evaluate_with_resolved(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path,
            "W1",
            "e1",
            "PUMP_BEARING",
            Severity.MAJOR,
            WarningStatus.RESOLVED,
            _NOW,
            handled_at=_NOW,
            handle_note="已处理",
            rule_version="1.0.0",
        )
        _insert_warning(
            db_path,
            "W2",
            "e2",
            "VALVE_LEAK",
            Severity.MAJOR,
            WarningStatus.RESOLVED,
            _NOW,
            handled_at=_NOW,
            handle_note="",
            rule_version="1.0.0",
        )
        e = repo.evaluate()
        assert e.metrics.total_warnings == 2
        assert e.metrics.resolved_count == 2
        assert e.metrics.valid_resolutions == 1
        assert e.metrics.accuracy == 0.5

    def test_evaluate_with_active(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, _NOW
        )
        e = repo.evaluate()
        assert e.metrics.total_warnings == 1
        assert e.metrics.false_negative_rate == 0.0  # 未过期

    def test_evaluate_with_period(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        old = _NOW - timedelta(days=10)
        _insert_warning(
            db_path, "W1", "e1", "PUMP_BEARING", Severity.MAJOR, WarningStatus.ACTIVE, old
        )
        e = repo.evaluate(period_hours=168)  # 7 天窗口
        assert e.metrics.total_warnings == 0

    def test_evaluate_with_rule_version(self, repo: WarningRepositoryExt, db_path: Path) -> None:
        _insert_warning(
            db_path,
            "W1",
            "e1",
            "PUMP_BEARING",
            Severity.MAJOR,
            WarningStatus.RESOLVED,
            _NOW,
            handled_at=_NOW,
            handle_note="ok",
            rule_version="1.0.0",
        )
        e = repo.evaluate(rule_version="1.0.0")
        assert e.metrics.total_warnings == 1
        e2 = repo.evaluate(rule_version="2.0.0")
        assert e2.metrics.total_warnings == 0
