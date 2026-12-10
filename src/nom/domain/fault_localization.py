"""故障定位域对象（F-DIAG-01，承接 GB/T 46129 6.3.1、7.3.4）。

基于 sensor_id 映射到设备/测点/故障模式，结合 FMEA 库与特征证据生成
可追溯的故障定位结论。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable

from nom.domain.fault import FaultMode
from nom.domain.fmea import FmeaEntry
from nom.ports.clock import Clock


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """单条证据（不可变）。"""

    source: str  # 来源：fmea / spectral / rule / manual
    key: str  # 证据键名
    value: str  # 证据值（人类可读）
    weight: float = 1.0  # 证据权重 [0, 1]

    def __post_init__(self) -> None:
        if not (0.0 <= self.weight <= 1.0):
            raise ValueError(f"weight 必须在 [0, 1] 内，实际 {self.weight}")


@dataclass(frozen=True, slots=True)
class FaultQuantification:
    """故障程度量化（不可变值对象，F-DIAG-01）。"""

    degradation_score: float  # [0, 1]，0=完好，1=完全失效
    remaining_life_impact: float  # 剩余寿命影响比例 [0, 1]
    severity_level: str  # critical / major / minor / info
    confidence_lower: float  # 置信区间下界
    confidence_upper: float  # 置信区间上界
    contributing_factors: tuple[str, ...]  # 主要贡献因子

    def __post_init__(self) -> None:
        for attr in (
            "degradation_score",
            "remaining_life_impact",
            "confidence_lower",
            "confidence_upper",
        ):
            v = getattr(self, attr)
            if not (0.0 <= v <= 1.0):
                raise ValueError(f"{attr} 必须在 [0, 1] 内，实际 {v}")
        if self.confidence_lower > self.confidence_upper:
            raise ValueError("confidence_lower 不能大于 confidence_upper")
        if self.severity_level not in ("critical", "major", "minor", "info"):
            raise ValueError(f"非法 severity_level: {self.severity_level}")

    @property
    def is_severe(self) -> bool:
        """是否需要立即关注。"""
        return self.severity_level in ("critical", "major")


@dataclass(frozen=True, slots=True)
class FaultCause:
    """故障原因推理结果（F-DET-01，承接 GB/T 46129 6.3.4、7.3.1）。

    结合 FMEA 原因、特征贡献因子与规则引擎，给出可追溯的故障原因链。
    所有字段不可变，保证审计可追溯。
    """

    primary_cause: str  # 主要原因
    secondary_causes: tuple[str, ...]  # 次要原因
    confidence: float  # 置信度 [0, 1]
    physical_model_refs: tuple[str, ...]  # 物理/机理模型引用
    suggested_actions: tuple[str, ...]  # 建议处置动作
    kb_refs: tuple[str, ...]  # 知识库引用
    inferred_at: datetime  # 推理时间戳

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"confidence 必须在 [0, 1] 内，实际 {self.confidence}")
        if not self.primary_cause.strip():
            raise ValueError("primary_cause 不能为空")


@dataclass(frozen=True, slots=True)
class FaultLocalizationResult:
    """故障定位结果（不可变值对象）。"""

    equipment_id: str
    sensor_id: str
    fault_mode: FaultMode
    fmea_entry: FmeaEntry | None
    location: str  # 物理位置描述
    confidence: float  # [0, 1]
    evidence: tuple[EvidenceItem, ...] = ()
    rule_version: str = "1.0"
    generated_at: datetime = field(default_factory=datetime.utcnow)
    status: str = "confirmed"
    quantification: FaultQuantification | None = None

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"confidence 必须在 [0, 1] 内，实际 {self.confidence}")
        if self.status not in ("confirmed", "uncertain", "insufficient"):
            raise ValueError(f"非法 status: {self.status}")

    # ------------------------------------------------------------------
    # 原因推理（F-DET-01）
    # ------------------------------------------------------------------
    @staticmethod
    def infer_causes(
        result: FaultLocalizationResult,
        *,
        feature_contributions: dict[str, float] | None = None,
        clock: Clock | None = None,
        rule_version: str = "1.0",
    ) -> FaultCause:
        """从故障定位结果推理故障原因（F-DET-01，GB/T 46129 6.3.4/7.3.1）。

        算法：
        1. 主要原因 = FMEA failure_cause（若已匹配）否则取 fault_mode.causes[0]
        2. 次要原因 = fault_mode.causes[1:] + 特征贡献因子 Top-3 对应的原因
        3. 置信度 = localization_confidence × 证据数量衰减 × 特征覆盖度
        4. 物理/机理模型引用 = FMEA sensor_mapping metric + fault_mode.fmea_ref
        5. 建议动作 = fault_mode.actions + FMEA detection_method 推导的检查项
        6. KB 引用 = fault_mode.kb_refs

        参数:
            result: 故障定位结果
            feature_contributions: 特征贡献因子 {feature_name: contribution [0,1]}
            clock: 时间来源（注入，禁止直接 datetime.utcnow()）
            rule_version: 推理规则版本号

        返回:
            FaultCause 不可变值对象
        """

        now = clock.now_utc() if clock else datetime(1970, 1, 1)
        feature_contributions = feature_contributions or {}

        # 1. 主要原因
        if result.fmea_entry and result.fmea_entry.failure_cause.strip():
            primary = result.fmea_entry.failure_cause
        elif result.fault_mode.causes:
            primary = result.fault_mode.causes[0]
        else:
            primary = f"{result.fault_mode.name_zh}（无预定义原因）"

        # 2. 次要原因
        secondary: list[str] = (
            list(result.fault_mode.causes[1:]) if result.fault_mode.causes else []
        )
        # 特征贡献因子 Top-3 转译为次要原因
        sorted_features = sorted(feature_contributions.items(), key=lambda x: -x[1])
        for feat_name, contrib in sorted_features[:3]:
            if contrib >= 0.1:
                secondary.append(f"特征因子 {feat_name}（贡献度 {contrib:.2f}）")

        # 3. 置信度：基础置信度 × 证据衰减 × 特征覆盖度
        n_evidence = len(result.evidence)
        evidence_decay = min(1.0, 0.5 + n_evidence * 0.1)
        n_features = len(feature_contributions)
        feature_coverage = min(1.0, 0.3 + n_features * 0.15)
        confidence = result.confidence * evidence_decay * feature_coverage
        confidence = max(0.0, min(1.0, round(confidence, 3)))

        # 4. 物理/机理模型引用
        refs: list[str] = []
        if result.fmea_entry:
            for sm in result.fmea_entry.sensor_mapping:
                refs.append(f"测点={sm.metric} 量程=[{sm.range_min},{sm.range_max}] {sm.unit}")
        if result.fault_mode.fmea_ref:
            refs.append(f"FMEA={result.fault_mode.fmea_ref}")
        refs.append(f"规则版本={rule_version}")

        # 5. 建议动作
        actions: list[str] = list(result.fault_mode.actions)
        if result.fmea_entry:
            actions.append(f"检测方法：{result.fmea_entry.detection_method}")
        if result.quantification and result.quantification.is_severe:
            actions.insert(0, "【紧急】建议立即停机检查，通知专业工程师复核")

        # 6. KB 引用
        kb_refs = list(result.fault_mode.kb_refs)

        return FaultCause(
            primary_cause=primary,
            secondary_causes=tuple(secondary),
            confidence=confidence,
            physical_model_refs=tuple(refs),
            suggested_actions=tuple(actions),
            kb_refs=tuple(kb_refs),
            inferred_at=now,
        )


@runtime_checkable
class DiagnosticRepository(Protocol):
    """诊断结果仓储端口。"""

    def save(self, result: FaultLocalizationResult) -> None: ...
    def get_by_equipment(
        self, equipment_id: str, *, limit: int = 50
    ) -> list[FaultLocalizationResult]: ...
    def get_by_sensor(
        self, sensor_id: str, *, limit: int = 50
    ) -> list[FaultLocalizationResult]: ...


@dataclass(frozen=True, slots=True)
class LocalizationQuery:
    """故障定位查询参数。"""

    sensor_id: str
    equipment_id: str
    features: dict[str, float] = field(default_factory=dict)
    quality: str = "good"  # good / suspect / bad / missing / unknown
    extra_hints: tuple[str, ...] = ()
