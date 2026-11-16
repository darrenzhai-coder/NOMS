"""故障原因推理应用服务（F-DET-01，承接 GB/T 46129 6.3.4、7.3.1）。

结合 FMEA 原因 + 特征贡献因子 + 规则引擎，生成可追溯的故障原因链。
不直接访问外部资源，所有依赖经端口注入。
"""

from __future__ import annotations

from dataclasses import replace

from nom.domain.fault_localization import (
    FaultCause,
    FaultLocalizationResult,
)
from nom.domain.rule import RuleSet
from nom.ports.clock import Clock


class CausalService:
    """故障原因推理应用服务（F-DET-01）。"""

    def __init__(
        self,
        *,
        clock: Clock,
        rule_version: str = "1.0",
    ) -> None:
        self._clock = clock
        self._rule_version = rule_version

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------
    def infer_causes(
        self,
        result: FaultLocalizationResult,
        *,
        feature_contributions: dict[str, float] | None = None,
        rules: RuleSet | None = None,
    ) -> FaultCause:
        """从故障定位结果推理故障原因。

        算法：
        1. 调用 FaultLocalizationResult.infer_causes() 生成基础原因
        2. 若传入规则集，按 fault_hint 匹配规则并修正置信度与次要原因
        3. 返回不可变 FaultCause 值对象

        参数:
            result: 故障定位结果
            feature_contributions: 特征贡献因子 {feature: contribution [0,1]}
            rules: 可选诊断规则集，用于修正推理结果

        返回:
            FaultCause 不可变值对象
        """
        # 1. 基础推理
        cause = FaultLocalizationResult.infer_causes(
            result,
            feature_contributions=feature_contributions,
            clock=self._clock,
            rule_version=self._rule_version,
        )

        # 2. 诊断规则修正
        if rules is not None:
            cause = self._apply_diagnostic_rules(result, cause, rules)

        return cause

    def get_causes_by_result(self, result_id: str) -> list[FaultCause]:
        """按 result_id 查询历史推理结果。

        占位：未注入 CausalRepository 时返回空列表。
        实际实现由仓储适配器提供。
        """
        return []

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------
    def _apply_diagnostic_rules(
        self,
        result: FaultLocalizationResult,
        cause: FaultCause,
        rules: RuleSet,
    ) -> FaultCause:
        """应用诊断规则修正推理结果。

        按 fault_hint 匹配故障模式 code；命中则提升置信度并记录次要原因。
        """
        hits: list[str] = list(cause.secondary_causes)
        confidence_adj = 0.0

        for rule in rules.rules:
            if not rule.enabled:
                continue
            # fault_hint 匹配故障模式 code
            if rule.fault_hint == result.fault_mode.code:
                hits.append(f"规则命中：{id}")
                confidence_adj += 0.05  # 每条命中规则 +5% 置信度

        new_confidence = max(0.0, min(1.0, cause.confidence + confidence_adj))
        return replace(
            cause,
            secondary_causes=tuple(hits),
            confidence=new_confidence,
        )
