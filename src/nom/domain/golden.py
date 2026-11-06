"""领域层：黄金数据集回归基线（C-TEST-04）。

本模块定义黄金数据集值对象、区间断言与回归评估纯函数。
黄金数据集是只读的、版本化的，CI 用它做结论区间回归。

约束：
- 所有阈值来自配置，**禁止代码字面量**（C-DOM-03/05/09）
- 所有值对象为不可变 dataclass（frozen=True, slots=True）
- 区间计算函数为纯函数，无副作用
- 不依赖框架与基础设施（C-ARCH-01）
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from nom.domain.fault import Severity
from nom.domain.dataset import DatasetManifest

__all__ = [
    "AssertionKind",
    "GoldenAssertion",
    "GoldenScenario",
    "GoldenSuite",
    "RegressionResult",
    "SuiteReport",
    "evaluate_suite",
    "compute_confidence_interval",
    "compute_recall_rate",
    "compute_false_alarm_rate",
    "compute_rul_metrics",
    "compute_interval_coverage",
]

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

_TOLERANCE = 1e-9
"""浮点比较容差。"""


# ---------------------------------------------------------------------------
# 枚举：断言类型
# ---------------------------------------------------------------------------

class AssertionKind(StrEnum):
    """黄金数据集断言类型。"""

    RECALL_RATE = "recall_rate"
    FALSE_ALARM_RATE = "false_alarm_rate"
    HEALTH_SCORE_MIN = "health_score_min"
    RUL_MAE = "rul_mae"
    RUL_INTERVAL_COVERAGE = "rul_interval_coverage"
    RUL_BIAS = "rul_bias"


# ---------------------------------------------------------------------------
# 值对象：断言
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class GoldenAssertion:
    """黄金数据集断言（不可变）。

    断言类型 kind 对应的指标 actual 必须落在 [lower_bound, upper_bound] 内。
    阈值来自配置，本模块只定义区间计算与断言接口。
    """

    kind: AssertionKind
    metric: str
    lower_bound: float
    upper_bound: float
    description: str

    def __post_init__(self) -> None:
        """自校验：确保 bounds 合法。"""
        errors: list[str] = []
        if math.isnan(self.lower_bound) or math.isinf(self.lower_bound):
            errors.append("lower_bound 不能为 NaN 或 Inf")
        if math.isnan(self.upper_bound) or math.isinf(self.upper_bound):
            errors.append("upper_bound 不能为 NaN 或 Inf")
        if self.lower_bound > self.upper_bound:
            errors.append(
                f"lower_bound({self.lower_bound}) 必须 ≤ upper_bound({self.upper_bound})"
            )
        if errors:
            raise ValueError(f"GoldenAssertion 校验失败: {'; '.join(errors)}")

    def evaluate(self, actual: float) -> bool:
        """评估 actual 是否在 [lower, upper] 内（容差 ±1e-9）。

        Args:
            actual: 实际指标值。

        Returns:
            True 表示通过，False 表示失败。
        """
        if math.isnan(actual) or math.isinf(actual):
            return False
        lower = self.lower_bound - _TOLERANCE
        upper = self.upper_bound + _TOLERANCE
        return lower <= actual <= upper


# ---------------------------------------------------------------------------
# 值对象：场景断言集合
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class GoldenScenario:
    """黄金数据集场景断言集合（不可变）。

    一个场景包含若干断言，评估时按 scenario_id 索引。
    """

    id: str
    description: str
    scenario_spec_id: str
    fault_mode_code: str
    expected_severity: Severity
    assertions: tuple[GoldenAssertion, ...]

    def __post_init__(self) -> None:
        """自校验：确保 assertions 至少 1 个。"""
        if len(self.assertions) == 0:
            raise ValueError("assertions 至少需要 1 个")


# ---------------------------------------------------------------------------
# 值对象：断言套件
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class GoldenSuite:
    """黄金数据集断言套件（不可变）。

    套件是版本化的、只读的，包含若干场景断言。
    """

    version: str
    generated_at: datetime
    seed: int
    scenarios: tuple[GoldenScenario, ...]
    manifest: DatasetManifest

    def get(self, scenario_id: str) -> GoldenScenario | None:
        """按 id 查找场景，未找到返回 None。"""
        for s in self.scenarios:
            if s.id == scenario_id:
                return s
        return None

    def all_assertions(self) -> tuple[GoldenAssertion, ...]:
        """返回套件中所有断言。"""
        result: list[GoldenAssertion] = []
        for s in self.scenarios:
            result.extend(s.assertions)
        return tuple(result)

    def size(self) -> int:
        """返回场景数。"""
        return len(self.scenarios)

    @classmethod
    def empty(cls) -> GoldenSuite:
        """空套件（占位用）。"""
        return cls(
            version="0.0.0-placeholder",
            generated_at=datetime.now(),
            seed=0,
            scenarios=(),
            manifest=DatasetManifest(
                version="0.0.0-placeholder",
                generated_at=datetime.now(),
                seed=0,
                scenario_ids=(),
                equipment_ids=(),
                total_points=0,
                fault_modes=(),
                sha256="0" * 64,
            ),
        )


# ---------------------------------------------------------------------------
# 值对象：回归结果
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class RegressionResult:
    """单个断言的回归结果（不可变）。"""

    assertion: GoldenAssertion
    actual: float
    passed: bool
    lower_bound: float
    upper_bound: float


# ---------------------------------------------------------------------------
# 值对象：套件报告
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class SuiteReport:
    """套件评估报告（不可变）。"""

    suite: GoldenSuite
    results: tuple[RegressionResult, ...]
    passed_count: int
    failed_count: int
    total_count: int

    def ok(self) -> bool:
        """是否全部通过。"""
        return self.failed_count == 0

    def failures(self) -> tuple[RegressionResult, ...]:
        """返回所有失败结果。"""
        return tuple(r for r in self.results if not r.passed)


# ---------------------------------------------------------------------------
# 回归评估函数
# ---------------------------------------------------------------------------

def evaluate_suite(suite: GoldenSuite, metrics: dict[str, float]) -> SuiteReport:
    """评估套件中所有断言。

    Args:
        suite: 黄金数据集断言套件。
        metrics: 指标字典，key = f"{scenario_id}.{assertion.kind.value}"。

    Returns:
        套件评估报告。
    """
    results: list[RegressionResult] = []
    for scenario in suite.scenarios:
        for assertion in scenario.assertions:
            key = f"{scenario.id}.{assertion.kind.value}"
            actual = metrics.get(key)
            if actual is None:
                # 缺失 metrics 视为失败
                result = RegressionResult(
                    assertion=assertion,
                    actual=float("inf"),
                    passed=False,
                    lower_bound=assertion.lower_bound,
                    upper_bound=assertion.upper_bound,
                )
            else:
                passed = assertion.evaluate(actual)
                result = RegressionResult(
                    assertion=assertion,
                    actual=actual,
                    passed=passed,
                    lower_bound=assertion.lower_bound,
                    upper_bound=assertion.upper_bound,
                )
            results.append(result)

    passed_count = sum(1 for r in results if r.passed)
    failed_count = len(results) - passed_count
    return SuiteReport(
        suite=suite,
        results=tuple(results),
        passed_count=passed_count,
        failed_count=failed_count,
        total_count=len(results),
    )


# ---------------------------------------------------------------------------
# 区间计算函数（纯函数）
# ---------------------------------------------------------------------------

def compute_confidence_interval(
    values: tuple[float, ...], confidence: float = 0.95
) -> tuple[float, float]:
    """计算均值的置信区间（t 分布）。

    Args:
        values: 样本值序列。
        confidence: 置信度，默认 0.95。

    Returns:
        (lower, upper) 置信区间。n < 2 时返回 (mean, mean)；空序列返回 (inf, inf)。
    """
    if len(values) == 0:
        return (float("inf"), float("inf"))

    n = len(values)
    mean = sum(values) / n

    if n < 2:
        return (mean, mean)

    # 样本标准差
    variance = sum((x - mean) ** 2 for x in values) / (n - 1)
    std = math.sqrt(variance)

    # t 分布临界值（自由度 n-1）
    # 简化实现：使用正态近似（n >= 30 时误差可接受）
    # 对于小样本，使用硬编码的 t 表（自由度 1-30，95% 置信度）
    t_table_95 = {
        1: 12.706,
        2: 4.303,
        3: 3.182,
        4: 2.776,
        5: 2.571,
        6: 2.447,
        7: 2.365,
        8: 2.306,
        9: 2.262,
        10: 2.228,
        11: 2.201,
        12: 2.179,
        13: 2.160,
        14: 2.145,
        15: 2.131,
        16: 2.120,
        17: 2.110,
        18: 2.101,
        19: 2.093,
        20: 2.086,
        21: 2.080,
        22: 2.074,
        23: 2.069,
        24: 2.064,
        25: 2.060,
        26: 2.056,
        27: 2.052,
        28: 2.048,
        29: 2.045,
        30: 2.042,
    }

    # 仅支持 95% 置信度（简化实现）
    if abs(confidence - 0.95) > _TOLERANCE:
        raise ValueError("当前仅支持 95% 置信度")

    df = n - 1
    if df > 30:
        # 自由度 > 30 用正态近似
        t_crit = 1.96
    else:
        t_crit = t_table_95[df]

    margin = t_crit * std / math.sqrt(n)
    return (mean - margin, mean + margin)


def compute_recall_rate(tp: int, fn: int) -> float:
    """计算召回率。

    Args:
        tp: 真阳性数。
        fn: 假阴性数。

    Returns:
        召回率 = tp / (tp + fn)，分母为 0 时返回 0。
    """
    denominator = tp + fn
    if denominator == 0:
        return 0.0
    return tp / denominator


def compute_false_alarm_rate(fp: int, tn: int) -> float:
    """计算误报率。

    Args:
        fp: 假阳性数。
        tn: 真阴性数。

    Returns:
        误报率 = fp / (fp + tn)，分母为 0 时返回 0。
    """
    denominator = fp + tn
    if denominator == 0:
        return 0.0
    return fp / denominator


def compute_rul_metrics(errors: tuple[float, ...]) -> tuple[float, float, float]:
    """计算 RUL 误差指标。

    Args:
        errors: 误差序列（预测 - 实际）。

    Returns:
        (MAE, RMSE, bias)，空序列返回 (inf, inf, inf)。
    """
    if len(errors) == 0:
        return (float("inf"), float("inf"), float("inf"))

    n = len(errors)
    abs_sum = sum(abs(e) for e in errors)
    sq_sum = sum(e ** 2 for e in errors)
    bias = sum(errors) / n

    mae = abs_sum / n
    rmse = math.sqrt(sq_sum / n)

    return (mae, rmse, bias)


def compute_interval_coverage(
    predictions: tuple[tuple[float, float]], actuals: tuple[float, ...]
) -> float:
    """计算区间覆盖率。

    Args:
        predictions: 预测区间序列，每个元素为 (lower, upper)。
        actuals: 实际值序列。

    Returns:
        实际值落在预测区间内的比例，空序列返回 0。
    """
    if len(predictions) == 0 or len(actuals) == 0:
        return 0.0

    n = min(len(predictions), len(actuals))
    count = 0
    for i in range(n):
        lower, upper = predictions[i]
        actual = actuals[i]
        if lower <= actual <= upper:
            count += 1

    return count / n