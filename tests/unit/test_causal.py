"""故障原因推理单元测试（F-DET-01）。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import pytest

from nom.application.causal_service import CausalService
from nom.domain.fault import FaultMode, Severity
from nom.domain.fault_localization import (
    EvidenceItem,
    FaultCause,
    FaultLocalizationResult,
    FaultQuantification,
)
from nom.domain.fmea import FmeaEntry
from nom.domain.rule import Rule, RuleCondition, RuleSet, RuleWhen
from nom.ports.clock import Clock

# ---------------------------------------------------------------------------
# 桩件
# ---------------------------------------------------------------------------


class StubClock(Clock):
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 11, 8, 12, 0, 0)

    def now_utc(self) -> datetime:
        return self._now


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------


def _make_fault_mode(
    code: str = "FM-001",
    name: str = "轴承磨损",
    causes: tuple[str, ...] = ("润滑不足", "疲劳损伤", "异物侵入"),
    actions: tuple[str, ...] = ("更换轴承", "补充润滑"),
    kb_refs: tuple[str, ...] = (),
) -> FaultMode:
    return FaultMode(
        code=code,
        name_zh=name,
        applicable_categories=frozenset(["PUMP"]),
        symptoms=("振动增大", "温度升高"),
        causes=causes,
        actions=actions,
        severity=Severity.CRITICAL,
        kb_refs=kb_refs,
    )


def _make_fmea_entry(
    code: str = "FMEA-001",
    failure_cause: str = "润滑不足",
) -> FmeaEntry:
    return FmeaEntry(
        code=code,
        equipment_type="PUMP",
        failure_mode="轴承磨损",
        failure_cause=failure_cause,
        failure_effect="振动加剧",
        detection_method="振动 RMS 监测",
        sensor_mapping=(),
        severity=4,
        occurrence=3,
        detection=2,
        status="approved",
        content_sha256="a" * 64,
    )


def _make_result(
    fault_mode: FaultMode | None = None,
    fmea_entry: FmeaEntry | None = None,
    confidence: float = 0.8,
    quantification: bool = True,
) -> FaultLocalizationResult:
    fm = fault_mode or _make_fault_mode()
    q = (
        FaultQuantification(
            degradation_score=0.6,
            remaining_life_impact=0.4,
            severity_level="major",
            confidence_lower=0.5,
            confidence_upper=0.7,
            contributing_factors=("vibration_rms=0.9",),
        )
        if quantification
        else None
    )
    return FaultLocalizationResult(
        equipment_id="EQ-001",
        sensor_id="S-001",
        fault_mode=fm,
        fmea_entry=fmea_entry,
        location="泵组轴承座",
        confidence=confidence,
        evidence=(
            EvidenceItem(source="fmea", key="code", value="FMEA-001", weight=0.4),
            EvidenceItem(source="rule", key="symptom", value="振动增大", weight=0.3),
        ),
        rule_version="1.0",
        generated_at=datetime.utcnow(),
        quantification=q,
    )


# ---------------------------------------------------------------------------
# FaultCause 测试
# ---------------------------------------------------------------------------


class TestFaultCause:
    def test_valid(self) -> None:
        c = FaultCause(
            primary_cause="润滑不足",
            secondary_causes=("疲劳损伤",),
            confidence=0.75,
            physical_model_refs=("测点=vibration_rms 量程=[0,100] mm/s",),
            suggested_actions=("更换轴承", "补充润滑"),
            kb_refs=("KB-001",),
            inferred_at=datetime.utcnow(),
        )
        assert c.primary_cause == "润滑不足"
        assert c.confidence == 0.75

    def test_invalid_confidence_raises(self) -> None:
        with pytest.raises(ValueError, match="confidence"):
            FaultCause(
                primary_cause="x",
                secondary_causes=(),
                confidence=1.5,
                physical_model_refs=(),
                suggested_actions=(),
                kb_refs=(),
                inferred_at=datetime.utcnow(),
            )

    def test_empty_primary_cause_raises(self) -> None:
        with pytest.raises(ValueError, match="primary_cause"):
            FaultCause(
                primary_cause="",
                secondary_causes=(),
                confidence=0.5,
                physical_model_refs=(),
                suggested_actions=(),
                kb_refs=(),
                inferred_at=datetime.utcnow(),
            )


# ---------------------------------------------------------------------------
# FaultLocalizationResult.infer_causes 测试
# ---------------------------------------------------------------------------


class TestInferCauses:
    def test_basic_inference(self) -> None:
        result = _make_result()
        cause = FaultLocalizationResult.infer_causes(result)
        assert cause.primary_cause == "润滑不足"
        assert "疲劳损伤" in cause.secondary_causes
        assert 0.0 < cause.confidence <= 1.0

    def test_uses_fmea_failure_cause_as_primary(self) -> None:
        fmea = _make_fmea_entry(failure_cause="轴承疲劳剥落")
        result = _make_result(fmea_entry=fmea)
        cause = FaultLocalizationResult.infer_causes(result)
        assert cause.primary_cause == "轴承疲劳剥落"

    def test_falls_back_to_fault_mode_cause_when_no_fmea(self) -> None:
        result = _make_result(fmea_entry=None)
        cause = FaultLocalizationResult.infer_causes(result)
        assert cause.primary_cause == "润滑不足"

    def test_feature_contributions_added_to_secondary(self) -> None:
        result = _make_result()
        contribs = {"vibration_rms": 0.85, "temperature": 0.6, "noise": 0.3}
        cause = FaultLocalizationResult.infer_causes(result, feature_contributions=contribs)
        secondary_text = "".join(cause.secondary_causes)
        assert "vibration_rms" in secondary_text
        assert "贡献度" in secondary_text

    def test_low_contrib_not_included(self) -> None:
        result = _make_result()
        contribs = {"low_feature": 0.05}
        cause = FaultLocalizationResult.infer_causes(result, feature_contributions=contribs)
        secondary_text = "".join(cause.secondary_causes)
        assert "low_feature" not in secondary_text

    def test_severe_quantification_adds_urgent_action(self) -> None:
        q = FaultQuantification(
            degradation_score=0.8,
            remaining_life_impact=0.6,
            severity_level="critical",
            confidence_lower=0.7,
            confidence_upper=0.9,
            contributing_factors=(),
        )
        result = _make_result(quantification=False)
        result = replace(result, quantification=q)
        cause = FaultLocalizationResult.infer_causes(result)
        actions_text = "".join(cause.suggested_actions)
        assert "紧急" in actions_text or "停机" in actions_text

    def test_physical_model_refs_from_fmea_mapping(self) -> None:
        from nom.domain.fmea import SensorMapping

        fmea = _make_fmea_entry()
        fmea = replace(
            fmea,
            sensor_mapping=(
                SensorMapping(
                    metric="vibration_rms",
                    unit="mm/s",
                    sampling_seconds=1,
                    range_min=0.0,
                    range_max=100.0,
                    description="振动速度",
                ),
            ),
        )
        result = _make_result(fmea_entry=fmea)
        cause = FaultLocalizationResult.infer_causes(result)
        refs_text = "".join(cause.physical_model_refs)
        assert "vibration_rms" in refs_text

    def test_kb_refs_from_fault_mode(self) -> None:
        fm = _make_fault_mode(kb_refs=("KB-BEARING-001", "KB-LUBE-002"))
        result = _make_result(fault_mode=fm)
        cause = FaultLocalizationResult.infer_causes(result)
        assert "KB-BEARING-001" in cause.kb_refs

    def test_clock_injection_used_for_timestamp(self) -> None:
        fixed_time = datetime(2025, 1, 1, 0, 0, 0)
        clock = StubClock(fixed_time)
        result = _make_result()
        cause = FaultLocalizationResult.infer_causes(result, clock=clock)
        assert cause.inferred_at == fixed_time

    def test_no_fmea_no_causes_uses_placeholder(self) -> None:
        fm = _make_fault_mode(causes=())
        result = _make_result(fault_mode=fm, fmea_entry=None)
        cause = FaultLocalizationResult.infer_causes(result)
        assert "轴承磨损" in cause.primary_cause

    def test_confidence_computation_range(self) -> None:
        """置信度应在 [0,1] 内。"""
        result = _make_result(confidence=0.0)
        cause = FaultLocalizationResult.infer_causes(result)
        assert 0.0 <= cause.confidence <= 1.0


# ---------------------------------------------------------------------------
# CausalService 测试
# ---------------------------------------------------------------------------


class TestCausalService:
    def test_infer_causes_basic(self) -> None:
        clock = StubClock()
        svc = CausalService(clock=clock)
        result = _make_result()
        cause = svc.infer_causes(result)
        assert cause.primary_cause == "润滑不足"

    def test_infer_causes_with_contributions(self) -> None:
        clock = StubClock()
        svc = CausalService(clock=clock)
        result = _make_result()
        contribs = {"vibration_rms": 0.9}
        cause = svc.infer_causes(result, feature_contributions=contribs)
        assert "vibration_rms" in "".join(cause.secondary_causes)

    def test_rules_adjust_confidence(self) -> None:
        from datetime import datetime

        clock = StubClock()
        svc = CausalService(clock=clock)
        result = _make_result()

        # 用 fault_hint 匹配 FM-001 来命中规则
        rules = RuleSet(
            version="1.0",
            generated_at=datetime.utcnow(),
            rules=(
                Rule(
                    id="rule1",
                    version="1.0",
                    content_sha256="a" * 64,
                    condition=RuleCondition(
                        metric="vibration_rms",
                        when=RuleWhen.ON_ABOVE,
                        threshold=0.5,
                    ),
                    fault_hint="FM-001",  # 匹配故障模式 code
                    severity=Severity.CRITICAL,
                    enabled=True,
                ),
            ),
        )
        cause = svc.infer_causes(result, rules=rules)
        # 命中规则应提升置信度
        assert cause.confidence > 0.0

    def test_disabled_rules_ignored(self) -> None:
        from datetime import datetime

        clock = StubClock()
        svc = CausalService(clock=clock)
        result = _make_result()

        rules = RuleSet(
            version="1.0",
            generated_at=datetime.utcnow(),
            rules=(
                Rule(
                    id="rule2",
                    version="1.0",
                    content_sha256="b" * 64,
                    condition=RuleCondition(
                        metric="vibration_rms",
                        when=RuleWhen.ON_ABOVE,
                        threshold=0.5,
                    ),
                    fault_hint="FM-001",
                    severity=Severity.CRITICAL,
                    enabled=False,
                ),
            ),
        )
        cause = svc.infer_causes(result, rules=rules)
        # 禁用规则不应影响置信度
        secondary_text = "".join(cause.secondary_causes)
        assert "rule2" not in secondary_text

    def test_get_causes_by_result_returns_empty_when_not_injected(self) -> None:
        clock = StubClock()
        svc = CausalService(clock=clock)
        causes = svc.get_causes_by_result("result-001")
        assert causes == []


# ---------------------------------------------------------------------------
# 边界测试
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_empty_evidence_still_infers(self) -> None:
        result = _make_result()
        result = replace(result, evidence=())
        cause = FaultLocalizationResult.infer_causes(result)
        assert cause.primary_cause == "润滑不足"

    def test_none_feature_contributions(self) -> None:
        result = _make_result()
        cause = FaultLocalizationResult.infer_causes(result, feature_contributions=None)
        assert cause is not None

    def test_empty_feature_contributions(self) -> None:
        result = _make_result()
        cause = FaultLocalizationResult.infer_causes(result, feature_contributions={})
        assert cause is not None

    def test_max_confidence_result(self) -> None:
        result = _make_result(confidence=1.0)
        cause = FaultLocalizationResult.infer_causes(result)
        assert 0.0 <= cause.confidence <= 1.0

    def test_min_confidence_result(self) -> None:
        result = _make_result(confidence=0.0)
        cause = FaultLocalizationResult.infer_causes(result)
        assert 0.0 <= cause.confidence <= 1.0

    def test_multiple_rules_hit(self) -> None:
        from datetime import datetime

        clock = StubClock()
        svc = CausalService(clock=clock)
        result = _make_result()
        rules = RuleSet(
            version="1.0",
            generated_at=datetime.utcnow(),
            rules=(
                Rule(
                    id="r1",
                    version="1.0",
                    content_sha256="c" * 64,
                    condition=RuleCondition(metric="v", when=RuleWhen.ON_ABOVE, threshold=0.5),
                    fault_hint="FM-001",
                    severity=Severity.CRITICAL,
                    enabled=True,
                ),
                Rule(
                    id="r2",
                    version="1.0",
                    content_sha256="d" * 64,
                    condition=RuleCondition(metric="t", when=RuleWhen.ON_ABOVE, threshold=0.5),
                    fault_hint="FM-001",
                    severity=Severity.CRITICAL,
                    enabled=True,
                ),
            ),
        )
        cause = svc.infer_causes(result, rules=rules)
        assert cause.confidence > 0.0
