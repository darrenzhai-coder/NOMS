"""故障定位单元测试（F-DIAG-01）。"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from nom.adapters.diagnostic_sqlite import SqliteDiagnosticRepository
from nom.application.diagnostic_service import DiagnosticService, LocalizationQuery
from nom.domain.fault import FaultMode, FaultModeCatalog, Severity
from nom.domain.fault_localization import (
    DiagnosticRepository,
    EvidenceItem,
    FaultLocalizationResult,
    FaultQuantification,
)
from nom.domain.fmea import FmeaEntry, FmeaRepository
from nom.domain.rule_registry import RuleEntry, RuleRegistry, RuleType
from nom.ports.clock import Clock

# ---------------------------------------------------------------------------
# 桩件
# ---------------------------------------------------------------------------


class StubClock(Clock):
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 11, 8, 12, 0, 0)

    def now(self) -> datetime:
        return self._now


class StubFmeaRepo(FmeaRepository):
    def __init__(self, entries: list[FmeaEntry]) -> None:
        self._entries = entries

    def get_by_equipment_type(self, equipment_type: str) -> list[FmeaEntry]:  # noqa: ARG002
        return self._entries

    def get_by_code(self, code: str) -> FmeaEntry | None:  # noqa: ARG002
        return next((e for e in self._entries if e.code == code), None)

    def get_all(self) -> list[FmeaEntry]:
        return list(self._entries)


class StubRuleRegistry(RuleRegistry):
    def __init__(self, entries: list[RuleEntry]) -> None:
        self._entries = {e.name: e for e in entries}

    def get(self, name: str) -> RuleEntry | None:
        return self._entries.get(name)

    def list_by_type(self, rule_type: RuleType) -> list[RuleEntry]:  # noqa: ARG002
        return list(self._entries.values())

    def reload(self) -> None: ...

    def validate(self, entry: RuleEntry) -> list[str]:  # noqa: ARG002
        return []

    def get_version(self) -> str:
        return "1.0"


class StubDiagnosticRepo(DiagnosticRepository):
    def __init__(self) -> None:
        self._results: list[FaultLocalizationResult] = []

    def save(self, result: FaultLocalizationResult) -> None:
        self._results.append(result)

    def get_by_equipment(
        self, equipment_id: str, *, limit: int = 50
    ) -> list[FaultLocalizationResult]:  # noqa: ARG002
        return self._results[-limit:]

    def get_by_sensor(self, sensor_id: str, *, limit: int = 50) -> list[FaultLocalizationResult]:  # noqa: ARG002
        return [r for r in self._results if r.sensor_id == sensor_id][-limit:]


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------


def _make_fault_mode(code: str = "FM-001", name: str = "轴承磨损") -> FaultMode:
    return FaultMode(
        code=code,
        name_zh=name,
        applicable_categories=frozenset(["PUMP"]),
        symptoms=("振动增大", "温度升高"),
        causes=("润滑不足", "疲劳"),
        actions=("更换轴承", "补充润滑"),
        severity=Severity.CRITICAL,
    )


def _make_fmea_entry(code: str = "FMEA-001") -> FmeaEntry:
    return FmeaEntry(
        code=code,
        equipment_type="PUMP",
        failure_mode="轴承磨损",
        failure_cause="润滑不足",
        failure_effect="振动加剧",
        detection_method="振动 RMS 监测",
        sensor_mapping=(),
        severity=4,
        occurrence=3,
        detection=2,
        status="approved",
        content_sha256="a" * 64,
    )


def _make_service(
    fmea_entries: list[FmeaEntry] | None = None,
    fault_modes: list[FaultMode] | None = None,
    rule_entries: list[RuleEntry] | None = None,
) -> tuple[DiagnosticService, StubDiagnosticRepo]:
    clock = StubClock()
    fmea_repo = StubFmeaRepo(fmea_entries or [_make_fmea_entry()])
    catalog = FaultModeCatalog(
        version="1.0",
        generated_at=clock.now(),
        modes=tuple(fault_modes or [_make_fault_mode()]),
    )
    rule_reg = StubRuleRegistry(rule_entries or [])
    diag_repo = StubDiagnosticRepo()
    svc = DiagnosticService(
        fmea_repo=fmea_repo,
        fault_catalog=catalog,
        rule_registry=rule_reg,
        diag_repo=diag_repo,
        clock=clock,
    )
    return svc, diag_repo


# ---------------------------------------------------------------------------
# 测试
# ---------------------------------------------------------------------------


class TestEvidenceItem:
    def test_valid(self) -> None:
        e = EvidenceItem(source="fmea", key="code", value="test", weight=0.5)
        assert e.source == "fmea"
        assert e.weight == 0.5

    def test_invalid_weight_raises(self) -> None:
        with pytest.raises(ValueError, match="weight"):
            EvidenceItem(source="x", key="k", value="v", weight=1.5)


class TestFaultLocalizationResult:
    def test_valid(self) -> None:
        r = FaultLocalizationResult(
            equipment_id="EQ-001",
            sensor_id="S-001",
            fault_mode=_make_fault_mode(),
            fmea_entry=_make_fmea_entry(),
            location="泵组轴承座",
            confidence=0.8,
            evidence=(EvidenceItem(source="fmea", key="k", value="v", weight=0.4),),
            rule_version="1.0",
            generated_at=datetime.utcnow(),
            status="confirmed",
        )
        assert r.confidence == 0.8

    def test_invalid_confidence_raises(self) -> None:
        with pytest.raises(ValueError, match="confidence"):
            FaultLocalizationResult(
                equipment_id="EQ-001",
                sensor_id="S-001",
                fault_mode=_make_fault_mode(),
                fmea_entry=None,
                location="x",
                confidence=1.5,
                evidence=(),
                rule_version="1.0",
                generated_at=datetime.utcnow(),
            )

    def test_invalid_status_raises(self) -> None:
        with pytest.raises(ValueError, match="status"):
            FaultLocalizationResult(
                equipment_id="EQ-001",
                sensor_id="S-001",
                fault_mode=_make_fault_mode(),
                fmea_entry=None,
                location="x",
                confidence=0.5,
                evidence=(),
                rule_version="1.0",
                generated_at=datetime.utcnow(),
                status="invalid",
            )


class TestLocalizationQuery:
    def test_default(self) -> None:
        q = LocalizationQuery(sensor_id="S-001", equipment_id="EQ-001")
        assert q.sensor_id == "S-001"
        assert q.quality == "good"
        assert q.features == {}


class TestDiagnosticService:
    def test_localize_basic(self) -> None:
        svc, repo = _make_service()
        query = LocalizationQuery(
            sensor_id="PUMP-001",
            equipment_id="EQ-001",
            features={"vibration_rms": 0.9},
            extra_hints=("振动增大",),
        )
        result = svc.localize_fault(query)
        assert result.equipment_id == "EQ-001"
        assert result.sensor_id == "PUMP-001"
        assert result.confidence > 0.0
        assert result.status in ("confirmed", "uncertain", "insufficient")
        assert len(repo._results) == 1

    def test_localize_no_features_uses_default(self) -> None:
        svc, _ = _make_service()
        query = LocalizationQuery(sensor_id="S-001", equipment_id="EQ-001")
        result = svc.localize_fault(query)
        assert result.fault_mode.code == "FM-001"

    def test_localize_bad_quality_lowers_confidence(self) -> None:
        svc, _ = _make_service()
        q_good = LocalizationQuery(
            sensor_id="S-1", equipment_id="EQ-1", features={"vibration": 0.9}
        )
        q_bad = LocalizationQuery(
            sensor_id="S-2", equipment_id="EQ-2", features={"vibration": 0.9}, quality="bad"
        )
        r_good = svc.localize_fault(q_good)
        r_bad = svc.localize_fault(q_bad)
        assert r_bad.confidence < r_good.confidence

    def test_localize_bad_quality_sets_insufficient(self) -> None:
        svc, _ = _make_service()
        q = LocalizationQuery(sensor_id="S-1", equipment_id="EQ-1", quality="bad")
        r = svc.localize_fault(q)
        assert r.status == "insufficient"

    def test_get_history(self) -> None:
        svc, _ = _make_service()
        for i in range(3):
            svc.localize_fault(LocalizationQuery(sensor_id=f"S-{i}", equipment_id="EQ-001"))
        history = svc.get_history("EQ-001")
        assert len(history) == 3
        assert all(r.equipment_id == "EQ-001" for r in history)


class TestSqliteDiagnosticRepository:
    def test_save_and_get(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        repo = SqliteDiagnosticRepository(conn)
        result = FaultLocalizationResult(
            equipment_id="EQ-001",
            sensor_id="S-001",
            fault_mode=_make_fault_mode(),
            fmea_entry=_make_fmea_entry(),
            location="泵组轴承座",
            confidence=0.8,
            evidence=(EvidenceItem(source="fmea", key="k", value="v", weight=0.4),),
            rule_version="1.0",
            generated_at=datetime.utcnow(),
        )
        repo.save(result)
        rows = repo.get_by_equipment("EQ-001")
        assert len(rows) == 1
        assert rows[0].equipment_id == "EQ-001"
        assert rows[0].sensor_id == "S-001"
        assert rows[0].confidence == 0.8

    def test_get_by_sensor(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        repo = SqliteDiagnosticRepository(conn)
        base = FaultLocalizationResult(
            equipment_id="EQ-001",
            sensor_id="S-001",
            fault_mode=_make_fault_mode(),
            fmea_entry=None,
            location="x",
            confidence=0.5,
            evidence=(),
            rule_version="1.0",
            generated_at=datetime.utcnow(),
        )
        repo.save(base)
        repo.save(replace(base, sensor_id="S-002"))
        assert len(repo.get_by_sensor("S-001")) == 1
        assert len(repo.get_by_sensor("S-002")) == 1

    def test_limit(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        repo = SqliteDiagnosticRepository(conn)
        base = FaultLocalizationResult(
            equipment_id="EQ-001",
            sensor_id="S-001",
            fault_mode=_make_fault_mode(),
            fmea_entry=None,
            location="x",
            confidence=0.5,
            evidence=(),
            rule_version="1.0",
            generated_at=datetime.utcnow(),
        )
        for i in range(10):
            repo.save(replace(base, equipment_id=f"EQ-{i}"))
        rows = repo.get_by_equipment("EQ-001", limit=3)
        assert len(rows) <= 3


class TestEvidenceJsonRoundtrip:
    def test_json_roundtrip(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        repo = SqliteDiagnosticRepository(conn)
        evidence = (
            EvidenceItem(source="fmea", key="code", value="FMEA-001", weight=0.4),
            EvidenceItem(source="rule", key="symptom", value="振动增大", weight=0.3),
        )
        result = FaultLocalizationResult(
            equipment_id="EQ-001",
            sensor_id="S-001",
            fault_mode=_make_fault_mode(),
            fmea_entry=_make_fmea_entry(),
            location="x",
            confidence=0.7,
            evidence=evidence,
            rule_version="1.0",
            generated_at=datetime.utcnow(),
        )
        repo.save(result)
        rows = repo.get_by_equipment("EQ-001")
        assert len(rows[0].evidence) == 2
        assert rows[0].evidence[0].source == "fmea"
        assert rows[0].evidence[0].weight == 0.4


class TestFaultQuantification:
    def test_valid(self) -> None:
        q = FaultQuantification(
            degradation_score=0.6,
            remaining_life_impact=0.4,
            severity_level="major",
            confidence_lower=0.5,
            confidence_upper=0.7,
            contributing_factors=("vibration_rms=0.9", "FMEA 严重度=4"),
        )
        assert q.degradation_score == 0.6
        assert q.severity_level == "major"
        assert q.is_severe is True

    def test_info_not_severe(self) -> None:
        q = FaultQuantification(
            degradation_score=0.1,
            remaining_life_impact=0.05,
            severity_level="info",
            confidence_lower=0.0,
            confidence_upper=0.2,
            contributing_factors=(),
        )
        assert q.is_severe is False

    def test_invalid_degradation_raises(self) -> None:
        with pytest.raises(ValueError, match="degradation_score"):
            FaultQuantification(
                degradation_score=1.5,
                remaining_life_impact=0.1,
                severity_level="minor",
                confidence_lower=0.0,
                confidence_upper=0.2,
                contributing_factors=(),
            )

    def test_invalid_severity_raises(self) -> None:
        with pytest.raises(ValueError, match="severity_level"):
            FaultQuantification(
                degradation_score=0.5,
                remaining_life_impact=0.1,
                severity_level="unknown",
                confidence_lower=0.4,
                confidence_upper=0.6,
                contributing_factors=(),
            )

    def test_inverted_interval_raises(self) -> None:
        with pytest.raises(ValueError, match="confidence_lower"):
            FaultQuantification(
                degradation_score=0.5,
                remaining_life_impact=0.1,
                severity_level="minor",
                confidence_lower=0.7,
                confidence_upper=0.5,
                contributing_factors=(),
            )


class TestQuantificationIntegration:
    def test_localize_includes_quantification(self) -> None:
        svc, _ = _make_service()
        query = LocalizationQuery(
            sensor_id="PUMP-001",
            equipment_id="EQ-001",
            features={"vibration_rms": 0.8, "temperature": 0.6},
        )
        result = svc.localize_fault(query)
        assert result.quantification is not None
        assert 0.0 <= result.quantification.degradation_score <= 1.0
        assert 0.0 <= result.quantification.remaining_life_impact <= 1.0
        assert result.quantification.severity_level in ("critical", "major", "minor", "info")

    def test_no_features_still_quantifies(self) -> None:
        svc, _ = _make_service()
        query = LocalizationQuery(sensor_id="S-001", equipment_id="EQ-001")
        result = svc.localize_fault(query)
        assert result.quantification is not None

    def test_severe_degradation_sets_major_or_critical(self) -> None:
        svc, _ = _make_service()
        query = LocalizationQuery(
            sensor_id="S-001",
            equipment_id="EQ-001",
            features={"vibration_rms": 0.95, "temperature": 0.9, "noise": 0.85},
        )
        result = svc.localize_fault(query)
        assert result.quantification.severity_level in ("major", "critical")
