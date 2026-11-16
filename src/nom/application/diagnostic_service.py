"""故障定位应用服务（F-DIAG-01）。

基于 sensor_id 映射 + FMEA 库 + 特征证据生成可追溯的故障定位结论。
不直接访问外部资源，所有依赖经端口注入。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Protocol, runtime_checkable

from nom.domain.fault import FaultMode, FaultModeCatalog
from nom.domain.fault_localization import (
    DiagnosticRepository,
    EvidenceItem,
    FaultLocalizationResult,
    FaultQuantification,
    LocalizationQuery,
)
from nom.domain.fmea import FmeaEntry, FmeaRepository
from nom.domain.rule_registry import RuleRegistry
from nom.ports.clock import Clock


@runtime_checkable
class FeatureProvider(Protocol):
    """特征值提供端口（解耦具体特征计算实现）。"""

    def get_features(self, sensor_id: str) -> dict[str, float]: ...


class DiagnosticService:
    """故障定位应用服务。"""

    def __init__(
        self,
        *,
        fmea_repo: FmeaRepository,
        fault_catalog: FaultModeCatalog,
        rule_registry: RuleRegistry,
        diag_repo: DiagnosticRepository,
        clock: Clock,
        rule_version: str = "1.0",
    ) -> None:
        self._fmea_repo = fmea_repo
        self._fault_catalog = fault_catalog
        self._rule_registry = rule_registry
        self._diag_repo = diag_repo
        self._clock = clock
        self._rule_version = rule_version

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------
    def localize_fault(self, query: LocalizationQuery) -> FaultLocalizationResult:
        """对单个 sensor_id 做故障定位。"""
        evidence: list[EvidenceItem] = []
        now = self._clock.now()

        # 1. FMEA 条目匹配（按 equipment_type 反查）
        fmea_entries = self._fmea_repo.get_by_equipment_type(query.sensor_id.split("-")[0])
        fmea_match = _pick_best_fmea(fmea_entries, query)
        if fmea_match:
            evidence.append(
                EvidenceItem(
                    source="fmea",
                    key=f"fmea.{fmea_match.code}",
                    value=f"故障模式={fmea_match.failure_mode}; 原因={fmea_match.failure_cause}",
                    weight=0.4,
                )
            )

        # 2. 故障模式匹配（按特征 + 症状）
        fault_mode = self._match_fault_mode(query, evidence)

        # 3. 置信度综合
        confidence = self._compute_confidence(evidence, query.quality)
        status = self._decide_status(confidence, query.quality)

        # 4. 物理位置（从 FMEA 或 sensor_id 推导）
        location = fmea_match.detection_method if fmea_match else query.sensor_id

        fault_mode = self._match_fault_mode(query, evidence)
        confidence = self._compute_confidence(evidence, query.quality)
        status = self._decide_status(confidence, query.quality)

        result = FaultLocalizationResult(
            equipment_id=query.equipment_id,
            sensor_id=query.sensor_id,
            fault_mode=fault_mode,
            fmea_entry=fmea_match,
            location=location,
            confidence=confidence,
            evidence=tuple(evidence),
            rule_version=self._rule_version,
            generated_at=now,
            status=status,
        )
        # 量化依赖已构造好的 result
        quantification = self._quantify(result, query)
        result = replace(result, quantification=quantification)

        self._diag_repo.save(result)
        return result

    def get_history(self, equipment_id: str, *, limit: int = 50) -> list[FaultLocalizationResult]:
        """查询某设备的故障定位历史。"""
        return self._diag_repo.get_by_equipment(equipment_id, limit=limit)

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------
    def _match_fault_mode(
        self, query: LocalizationQuery, evidence: list[EvidenceItem]
    ) -> FaultMode:
        """按特征 + 症状匹配最可能的故障模式。"""
        # 默认：未匹配时返回「未知」占位模式
        default_mode = self._fault_catalog.modes[0] if self._fault_catalog.modes else None

        if not query.features:
            evidence.append(
                EvidenceItem(
                    source="rule", key="no_features", value="无特征输入，使用默认模式", weight=0.0
                )
            )
            return default_mode  # type: ignore[return-value]

        # 按症状关键词匹配
        hints = list(query.extra_hints)
        for k, v in query.features.items():
            if v > 0.8:
                hints.append(k)

        best_mode: FaultMode | None = None
        best_score = 0.0
        for mode in self._fault_catalog.modes:
            score = sum(1 for h in hints if mode.matches_symptom(h))
            if score > best_score:
                best_score = score
                best_mode = mode

        if best_mode is None:
            evidence.append(
                EvidenceItem(source="rule", key="no_match", value="无匹配故障模式", weight=0.1)
            )
            return default_mode  # type: ignore[return-value]

        evidence.append(
            EvidenceItem(
                source="rule",
                key=f"fault_mode.{best_mode.code}",
                value=f"匹配症状 {best_score} 条: {best_mode.name_zh}",
                weight=min(0.5, 0.1 + best_score * 0.1),
            )
        )
        return best_mode

    @staticmethod
    def _compute_confidence(evidence: list[EvidenceItem], quality: str) -> float:
        """综合置信度：证据加权平均 × 质量折扣。"""
        if not evidence:
            return 0.0
        raw = sum(e.weight for e in evidence) / len(evidence)
        quality_discount = {"good": 1.0, "suspect": 0.8, "bad": 0.5, "missing": 0.3, "unknown": 0.5}
        return max(0.0, min(1.0, raw * quality_discount.get(quality, 0.5)))

    @staticmethod
    def _decide_status(confidence: float, quality: str) -> str:
        """判定状态。"""
        if quality in ("bad", "missing"):
            return "insufficient"
        if confidence >= 0.7:
            return "confirmed"
        if confidence >= 0.4:
            return "uncertain"
        return "insufficient"

    def _quantify(
        self, result: FaultLocalizationResult, query: LocalizationQuery
    ) -> FaultQuantification:
        """基于特征 + FMEA 严重度计算故障程度量化（F-DIAG-01）。"""
        from nom.domain.fault_localization import FaultQuantification

        # 1. degradation_score：基于特征值与置信度
        feature_values = list(query.features.values())
        avg_feature = sum(feature_values) / len(feature_values) if feature_values else 0.5
        degradation = min(1.0, avg_feature * 0.6 + result.confidence * 0.4)

        # 2. remaining_life_impact：基于 FMEA 严重度 (severity 1..10 → 0..1)
        fmea_severity = result.fmea_entry.severity if result.fmea_entry else 5
        life_impact = min(1.0, fmea_severity / 10.0 * degradation)

        # 3. severity_level：基于 degradation 阈值
        if degradation >= 0.7:
            level = "critical"
        elif degradation >= 0.4:
            level = "major"
        elif degradation >= 0.2:
            level = "minor"
        else:
            level = "info"

        # 4. 置信区间：基于证据数量
        n = len(result.evidence)
        margin = 0.1 / max(1, n)
        lower = max(0.0, degradation - margin)
        upper = min(1.0, degradation + margin)

        # 5. 贡献因子
        factors: list[str] = []
        if result.fmea_entry:
            factors.append(f"FMEA 严重度={fmea_severity}")
        for k, v in sorted(query.features.items(), key=lambda x: -x[1])[:3]:
            factors.append(f"{k}={v:.2f}")

        return FaultQuantification(
            degradation_score=round(degradation, 3),
            remaining_life_impact=round(life_impact, 3),
            severity_level=level,
            confidence_lower=round(lower, 3),
            confidence_upper=round(upper, 3),
            contributing_factors=tuple(factors),
        )


def _pick_best_fmea(entries: list[FmeaEntry], query: LocalizationQuery) -> FmeaEntry | None:
    """从 FMEA 条目中挑选最匹配的一条（按特征关键词 + 状态）。"""
    approved = [e for e in entries if e.is_approved()]
    if not approved:
        return None
    # 简单策略：取第一个 approved 条目（实际应按 sensor_id 映射 + 特征匹配）
    hints = set(query.extra_hints)
    for k, v in query.features.items():
        if v > 0.5:
            hints.add(k)
    best = max(approved, key=lambda e: sum(1 for h in hints if h.lower() in e.failure_mode.lower()))
    return best
