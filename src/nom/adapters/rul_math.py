"""RUL 数值方法（F-RUL-01、6.4.4）。

从 ``rul_predictor`` 拆出，保证单文件 ≤400 行（C-ARCH-03）。
Bootstrap 使用固定种子，结果确定性可复现。
"""

from __future__ import annotations

import math
import random

__all__ = ["evaluate_effectiveness"]


def _linear_fit(values: list[float]) -> tuple[float, float, float]:
    """线性回归，返回 (slope, intercept, r2)。"""
    n = len(values)
    if n < 2:
        return (0.0, values[0] if values else 0.0, 0.0)
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    numerator = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    denominator = sum((i - x_mean) ** 2 for i in range(n))
    if denominator == 0:
        return (0.0, y_mean, 0.0)
    slope = numerator / denominator
    intercept = y_mean - slope * x_mean
    # R²
    ss_res = sum((v - (slope * i + intercept)) ** 2 for i, v in enumerate(values))
    ss_tot = sum((v - y_mean) ** 2 for v in values)
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return (slope, intercept, r2)


def _bootstrap_ci(
    values: list[float], n_bootstrap: int = 100, seed: int = 42
) -> tuple[float, float]:
    """Bootstrap 重采样计算置信区间。"""
    if len(values) < 3:
        return (0.0, 0.0)
    rng = random.Random(seed)
    slopes: list[float] = []
    for _ in range(n_bootstrap):
        sample = [rng.choice(values) for _ in range(len(values))]
        slope, _, _ = _linear_fit(sample)
        slopes.append(slope)
    slopes.sort()
    lo = slopes[int(n_bootstrap * 0.05)]
    hi = slopes[int(n_bootstrap * 0.95)]
    return (lo, hi)


def _compute_residuals(values: list[float], slope: float, intercept: float) -> list[float]:
    """计算残差序列。"""
    return [v - (slope * i + intercept) for i, v in enumerate(values)]


def _compute_residual_std(residuals: list[float]) -> float:
    """计算残差标准差。"""
    n = len(residuals)
    if n < 2:
        return 0.0
    mean = sum(residuals) / n
    variance = sum((r - mean) ** 2 for r in residuals) / (n - 1)
    return math.sqrt(max(0.0, variance))


def _compute_prediction_interval(
    rul_hours: float,
    residual_std: float,
    hours_per_index: float,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """计算预测区间（含残差不确定性）。

    预测区间 = 点估计 ± z * residual_std * sqrt(1 + 1/n) * hours_per_index
    """
    if residual_std <= 0 or hours_per_index <= 0:
        return (rul_hours * 0.8, rul_hours * 1.2)
    # 95% 置信度 z ≈ 1.96
    z = 1.96 if abs(confidence - 0.95) < 1e-9 else 1.645
    margin = z * residual_std * hours_per_index
    lo = max(0.0, rul_hours - margin)
    hi = rul_hours + margin
    return (lo, hi)


def _compute_uncertainty_interval(
    rul_hours: float,
    slope_lo: float,
    slope_hi: float,
    intercept: float,
    hours_per_index: float,
) -> tuple[float, float]:
    """计算不确定度区间（基于 Bootstrap 斜率）。"""
    if slope_lo >= 0 and slope_hi >= 0:
        return (rul_hours * 0.8, rul_hours * 1.2)
    if slope_lo < 0 and slope_hi < 0:
        rul_lo = -intercept / slope_hi
        rul_hi = -intercept / slope_lo
        if hours_per_index > 0:
            rul_lo *= hours_per_index
            rul_hi *= hours_per_index
        return (max(0.0, rul_lo), max(rul_lo, rul_hi))
    return (rul_hours * 0.8, rul_hours * 1.2)


def evaluate_effectiveness(
    predictions: tuple[tuple[float, float, float], ...],
    actuals: tuple[float, ...],
) -> dict[str, float]:
    """评估 RUL 预测有效性（F-RUL-01、6.4.4）。

    Args:
        predictions: 预测序列，每个元素为 (point, lower, upper)。
        actuals: 实际 RUL 序列。

    Returns:
        有效性指标字典：
        - interval_coverage: 区间覆盖率（实际值落在预测区间内的比例）
        - mean_absolute_error: 平均绝对误差
        - root_mean_squared_error: 均方根误差
        - bias: 预测偏差（正=高估，负=低估）
        - mean_interval_width: 平均区间宽度
    """
    n = min(len(predictions), len(actuals))
    if n == 0:
        return {
            "interval_coverage": 0.0,
            "mean_absolute_error": float("inf"),
            "root_mean_squared_error": float("inf"),
            "bias": float("inf"),
            "mean_interval_width": float("inf"),
        }

    coverage = 0
    abs_errors: list[float] = []
    sq_errors: list[float] = []
    interval_widths: list[float] = []

    for i in range(n):
        point, lower, upper = predictions[i]
        actual = actuals[i]
        if lower <= actual <= upper:
            coverage += 1
        abs_errors.append(abs(point - actual))
        sq_errors.append((point - actual) ** 2)
        interval_widths.append(upper - lower)

    mae = sum(abs_errors) / n if abs_errors else float("inf")
    rmse = math.sqrt(sum(sq_errors) / n) if sq_errors else float("inf")
    bias = (
        sum(
            point - actual
            for (point, _, _), actual in zip(predictions[:n], actuals[:n], strict=False)
        )
        / n
    )
    mean_width = sum(interval_widths) / n if interval_widths else float("inf")

    return {
        "interval_coverage": coverage / n,
        "mean_absolute_error": mae,
        "root_mean_squared_error": rmse,
        "bias": bias,
        "mean_interval_width": mean_width,
    }
