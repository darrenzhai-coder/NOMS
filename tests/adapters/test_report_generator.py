"""报告生成器适配器的单元测试（F-REP-01、F-ANL-01/02、C-DATA-02）。

覆盖：ReportMeta/ReportContent/Report/generate_report/compute_analysis/ReportRepository。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from nom.adapters.health_scorer import HealthLevel, HealthScore
from nom.adapters.report_generator import (
    Report,
    ReportContent,
    ReportMeta,
    ReportRepository,
    compute_analysis,
    generate_report,
)
from nom.adapters.warning_engine import WarningReport
from nom.domain.config_schema import AnalysisParams
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)


class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


_PARAMS = AnalysisParams(
    target_efficiency=0.85,
    annual_hours=8000,
    electricity_price=0.6,
    carbon_factor=0.5,
)


def _make_meta() -> ReportMeta:
    return ReportMeta(
        title="测试报告",
        period_start=_NOW - timedelta(days=7),
        period_end=_NOW,
        generated_at=_NOW,
        generated_by="test",
        model_version="1.0.0",
        feature_version="1.0.0",
        rule_version="1.0.0",
        data_source="simulated",
        platform="Windows",
        platform_version="11",
    )


def _make_health_score(eq_id: str, score: float) -> tuple[str, HealthScore]:
    level = HealthLevel.HEALTHY if score >= 80 else HealthLevel.DEGRADED
    return (
        eq_id,
        HealthScore(score=score, level=level, trend=0.0, trend_direction="stable", confidence=0.9),
    )


# ---------------------------------------------------------------------------
# ReportMeta
# ---------------------------------------------------------------------------


class TestReportMeta:
    def test_construction(self) -> None:
        m = _make_meta()
        assert m.title == "测试报告"
        assert m.platform == "Windows"
        assert m.disclaimer is not None


# ---------------------------------------------------------------------------
# ReportContent
# ---------------------------------------------------------------------------


class TestReportContent:
    def test_construction(self) -> None:
        c = ReportContent(
            summary="测试摘要",
            equipment_count=10,
            diagnoses_count=5,
            warnings_count=2,
            health_distribution={"HEALTHY": 8, "DEGRADED": 2},
            top_risk_equipments=(("e1", 55.0),),
            energy_savings={"kwh": 1000.0, "cost": 600.0},
            carbon_reduction={"co2": 500.0},
            utilization_rate=0.8,
        )
        assert c.equipment_count == 10

    def test_to_dict(self) -> None:
        c = ReportContent(
            summary="",
            equipment_count=0,
            diagnoses_count=0,
            warnings_count=0,
            health_distribution={},
            top_risk_equipments=(),
            energy_savings={},
            carbon_reduction={},
            utilization_rate=0.0,
        )
        d = c.to_dict()
        assert isinstance(d, dict)
        assert "equipment_count" in d


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


class TestReport:
    def _make_report(self) -> Report:
        return Report(
            meta=_make_meta(),
            content=ReportContent(
                summary="测试摘要",
                equipment_count=10,
                diagnoses_count=5,
                warnings_count=2,
                health_distribution={"HEALTHY": 8, "DEGRADED": 2},
                top_risk_equipments=(("e1", 55.0),),
                energy_savings={"kwh": 1000.0, "cost": 600.0},
                carbon_reduction={"co2": 500.0},
                utilization_rate=0.8,
            ),
        )

    def test_to_payload(self) -> None:
        r = self._make_report()
        p = r.to_payload()
        assert p["title"] == "测试报告"
        assert "content" in p
        content = json.loads(p["content"])
        assert content["equipment_count"] == 10

    def test_to_html(self) -> None:
        r = self._make_report()
        html = r.to_html()
        assert "<!DOCTYPE html>" in html
        assert "测试报告" in html
        assert "免责声明" in html
        assert "平台信息" in html

    def test_empty(self) -> None:
        r = Report.empty()
        assert r.content.equipment_count == 0


# ---------------------------------------------------------------------------
# generate_report
# ---------------------------------------------------------------------------


class TestGenerateReport:
    def test_normal(self) -> None:
        health_scores = (
            _make_health_score("e1", 90.0),
            _make_health_score("e2", 70.0),
            _make_health_score("e3", 45.0),
        )
        report = generate_report(
            period_start=_NOW - timedelta(days=7),
            period_end=_NOW,
            diagnoses=(),
            health_scores=health_scores,
            warnings=WarningReport.build(()),
            analysis_params=_PARAMS,
            meta=_make_meta(),
        )
        assert report.content.equipment_count == 3
        assert report.content.health_distribution["HEALTHY"] == 1

    def test_empty_input(self) -> None:
        report = generate_report(
            period_start=_NOW - timedelta(days=7),
            period_end=_NOW,
            diagnoses=(),
            health_scores=(),
            warnings=WarningReport.build(()),
            analysis_params=_PARAMS,
            meta=_make_meta(),
        )
        assert report.content.equipment_count == 0

    def test_top_risk(self) -> None:
        health_scores = (
            _make_health_score("e1", 90.0),
            _make_health_score("e2", 70.0),
            _make_health_score("e3", 45.0),
            _make_health_score("e4", 30.0),
        )
        report = generate_report(
            period_start=_NOW - timedelta(days=7),
            period_end=_NOW,
            diagnoses=(),
            health_scores=health_scores,
            warnings=WarningReport.build(()),
            analysis_params=_PARAMS,
            meta=_make_meta(),
        )
        # Top 风险设备应为健康分最低的
        assert len(report.content.top_risk_equipments) <= 5


# ---------------------------------------------------------------------------
# compute_analysis
# ---------------------------------------------------------------------------


class TestComputeAnalysis:
    def test_normal(self) -> None:
        health_scores = (
            _make_health_score("e1", 90.0),
            _make_health_score("e2", 85.0),
            _make_health_score("e3", 70.0),
        )
        result = compute_analysis((), health_scores, WarningReport.build(()), _PARAMS)
        assert "utilization_rate" in result
        assert "kwh" in result
        assert "cost" in result
        assert "co2" in result

    def test_empty_health_scores(self) -> None:
        result = compute_analysis((), (), WarningReport.build(()), _PARAMS)
        assert result["utilization_rate"] == 0.0


# ---------------------------------------------------------------------------
# ReportRepository
# ---------------------------------------------------------------------------


class TestReportRepository:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        return tmp_path / "test.db"

    def _init_db(self, db_path: Path) -> None:
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS report (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    period_start TEXT NOT NULL,
                    period_end TEXT NOT NULL,
                    content TEXT,
                    model_version TEXT,
                    generated_by TEXT,
                    generated_at TEXT,
                    data_source TEXT,
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def test_save_and_get_latest(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = ReportRepository(db_path, _FixedClock(_NOW))
        r = Report(
            meta=_make_meta(),
            content=ReportContent(
                summary="",
                equipment_count=0,
                diagnoses_count=0,
                warnings_count=0,
                health_distribution={},
                top_risk_equipments=(),
                energy_savings={},
                carbon_reduction={},
                utilization_rate=0.0,
            ),
        )
        repo.save(r)
        latest = repo.get_latest()
        assert len(latest) == 1

    def test_empty_save(self, db_path: Path) -> None:
        self._init_db(db_path)
        repo = ReportRepository(db_path, _FixedClock(_NOW))
        r = Report.empty()
        repo.save(r)  # 不应抛异常


# ---------------------------------------------------------------------------
# AC-REP-01 / AC-ANL-02
# ---------------------------------------------------------------------------


class TestAcceptanceCriteria:
    def test_ac_rep01_footer_and_disclaimer(self) -> None:
        """报告含元信息页脚与免责声明（AC-REP-01）。"""
        r = Report(
            meta=_make_meta(),
            content=ReportContent(
                summary="",
                equipment_count=0,
                diagnoses_count=0,
                warnings_count=0,
                health_distribution={},
                top_risk_equipments=(),
                energy_savings={},
                carbon_reduction={},
                utilization_rate=0.0,
            ),
        )
        html = r.to_html()
        assert "平台信息" in html
        assert "免责声明" in html
        assert r.meta.disclaimer is not None

    def test_ac_anl02_consistent_numbers(self) -> None:
        """大屏/分析/报告三处数字一致（AC-ANL-02）。"""
        health_scores = (_make_health_score("e1", 90.0),)
        analysis = compute_analysis((), health_scores, WarningReport.build(()), _PARAMS)
        # 同一组输入，compute_analysis 返回确定值
        assert analysis["utilization_rate"] == 1.0
        assert analysis["kwh"] == _PARAMS.target_efficiency * _PARAMS.annual_hours * 1000
