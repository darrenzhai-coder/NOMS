"""领域层：归一化预处理（F-FEAT-01、GB/T 46129—2025 6.1.3.2）。

提供归一化方法枚举、配置值对象与纯函数，
供特征计算与数据重组标准化使用。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

__all__ = [
    "NormalizationMethod",
    "NormalizationConfig",
    "NormalizationError",
    "normalize",
]


class NormalizationMethod(StrEnum):
    """归一化方法。"""

    ZSCORE = "zscore"
    MIN_MAX = "min_max"
    ROBUST = "robust"


@dataclass(frozen=True, slots=True)
class NormalizationConfig:
    """归一化配置值对象。

    参数约束：
    - min_max：range_min < range_max
    - zscore：window_size >= 10
    - robust：window_size >= 10，iqr_multiplier > 0
    """

    method: NormalizationMethod
    range_min: float = 0.0
    range_max: float = 1.0
    window_size: int = 100
    iqr_multiplier: float = 1.5

    def __post_init__(self) -> None:
        errors: list[str] = []

        if self.method == NormalizationMethod.MIN_MAX:
            if self.range_min >= self.range_max:
                errors.append(
                    f"min_max: range_min({self.range_min}) 必须 < range_max({self.range_max})"
                )

        elif self.method == NormalizationMethod.ZSCORE:
            if self.window_size < 10:
                errors.append(f"zscore: window_size({self.window_size}) 必须 >= 10")

        elif self.method == NormalizationMethod.ROBUST:
            if self.window_size < 10:
                errors.append(f"robust: window_size({self.window_size}) 必须 >= 10")
            if self.iqr_multiplier <= 0:
                errors.append(f"robust: iqr_multiplier({self.iqr_multiplier}) 必须 > 0")

        if errors:
            raise ValueError(f"NormalizationConfig: {'; '.join(errors)}")


class NormalizationError(ValueError):
    """归一化计算错误。"""


def normalize(data: list[float], config: NormalizationConfig) -> list[float]:
    """归一化纯函数（F-FEAT-01、GB/T 46129—2025 6.1.3.2）。

    参数:
        data: 原始时序数据。
        config: 归一化配置。

    返回:
        归一化后的数据（长度与输入相同）。

    抛出:
        NormalizationError: 数据为空或计算失败。
    """
    if not data:
        raise NormalizationError("归一化数据不能为空")

    n = len(data)

    if config.method == NormalizationMethod.MIN_MAX:
        lo, hi = config.range_min, config.range_max
        if lo >= hi:
            raise NormalizationError(f"range_min({lo}) 必须 < range_max({hi})")
        data_min = min(data)
        data_max = max(data)
        if data_max == data_min:
            return [0.0] * n
        scale = hi - lo
        return [lo + (x - data_min) / (data_max - data_min) * scale for x in data]

    if config.method == NormalizationMethod.ZSCORE:
        ws = config.window_size
        if n < ws:
            mean = sum(data) / n
            var = sum((x - mean) ** 2 for x in data) / n
            std = math.sqrt(var) if var > 0 else 1.0
            return [(x - mean) / std for x in data]
        half = ws // 2
        result: list[float] = [0.0] * n
        for i in range(n):
            start = max(0, i - half)
            end = min(n, i + half)
            window = data[start:end]
            w_mean = sum(window) / len(window)
            w_var = sum((x - w_mean) ** 2 for x in window) / len(window)
            w_std = math.sqrt(w_var) if w_var > 0 else 1.0
            result[i] = (data[i] - w_mean) / w_std
        return result

    if config.method == NormalizationMethod.ROBUST:
        ws = config.window_size
        k = config.iqr_multiplier
        if n < ws:
            sorted_data = sorted(data)
            q1_idx = (n - 1) * 25 // 100
            q3_idx = (n - 1) * 75 // 100
            q1 = sorted_data[q1_idx]
            q3 = sorted_data[q3_idx]
            iqr = q3 - q1
            if iqr <= 0:
                iqr = 1.0
            median = sorted_data[n // 2]
            return [(x - median) / (k * iqr) for x in data]
        half = ws // 2
        result: list[float] = [0.0] * n
        for i in range(n):
            start = max(0, i - half)
            end = min(n, i + half)
            window = sorted(data[start:end])
            wn = len(window)
            q1 = window[(wn - 1) * 25 // 100]
            q3 = window[(wn - 1) * 75 // 100]
            iqr = q3 - q1
            if iqr <= 0:
                iqr = 1.0
            median = window[wn // 2]
            result[i] = (data[i] - median) / (k * iqr)
        return result

    # 不可达（枚举已穷尽）
    raise NormalizationError(f"未知归一化方法：{config.method}")
