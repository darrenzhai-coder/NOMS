"""数据压缩与重组适配器（F-FEAT-01、C-DATA-02）。

实现：
- 数据压缩（差分编码、最小-最大归一化）
- 数据标准化（Z-score 标准化）
- 数据重组（多特征集合并）
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

from nom.adapters.feature_computer import FeatureSet, FeatureVector

__all__ = [
    "CompressedFeatures",
    "compress_features",
    "standardize_features",
    "merge_feature_sets",
]


# ---------------------------------------------------------------------------
# 压缩特征结果
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CompressedFeatures:
    """压缩后的特征集（用于存储优化）。"""

    equipment_id: str
    observed_at: datetime
    feature_version: str
    compressed_values: dict[str, float]
    original_size: int
    compressed_size: int
    compression_ratio: float


# ---------------------------------------------------------------------------
# 数据压缩
# ---------------------------------------------------------------------------


def compress_features(
    features: FeatureSet,
    method: str = "delta",
) -> CompressedFeatures:
    """压缩特征集。

    参数:
        features: 原始特征集
        method: 压缩方法，可选 "delta"（差分编码）或 "minmax"（归一化）

    返回:
        CompressedFeatures 压缩后的特征集
    """
    if not features.vectors:
        return CompressedFeatures(
            equipment_id=features.equipment_id,
            observed_at=features.observed_at,
            feature_version=features.feature_version,
            compressed_values={},
            original_size=0,
            compressed_size=0,
            compression_ratio=0.0,
        )

    vector = features.vectors[0]
    values = vector.values
    original_size = len(values)

    if method == "delta":
        # 差分编码：对相邻特征值做差分
        sorted_keys = sorted(values.keys())
        compressed: dict[str, float] = {}
        prev_val: float | None = None
        for key in sorted_keys:
            val = values[key]
            if prev_val is None:
                compressed[key] = val
            else:
                compressed[f"{key}_delta"] = val - prev_val
            prev_val = val
    elif method == "minmax":
        # 最小-最大归一化
        if values:
            min_val = min(values.values())
            max_val = max(values.values())
            range_val = max_val - min_val if max_val != min_val else 1.0
            compressed = {f"{key}_norm": (val - min_val) / range_val for key, val in values.items()}
        else:
            compressed = {}
    else:
        # 默认：直接存储
        compressed = dict(values)

    compressed_size = len(compressed)
    ratio = compressed_size / original_size if original_size > 0 else 0.0

    return CompressedFeatures(
        equipment_id=features.equipment_id,
        observed_at=features.observed_at,
        feature_version=features.feature_version,
        compressed_values=compressed,
        original_size=original_size,
        compressed_size=compressed_size,
        compression_ratio=ratio,
    )


# ---------------------------------------------------------------------------
# 数据标准化
# ---------------------------------------------------------------------------


def standardize_features(
    features: FeatureSet,
    reference: dict[str, tuple[float, float]] | None = None,
) -> FeatureSet:
    """标准化特征集（Z-score 标准化）。

    参数:
        features: 原始特征集
        reference: 参考均值与标准差字典，格式 {"feature": (mean, std)}
                   若为 None，则使用当前特征集计算

    返回:
        FeatureSet 标准化后的特征集
    """
    if not features.vectors:
        return features

    vector = features.vectors[0]
    values = dict(vector.values)

    if reference is None:
        # 计算当前特征集的统计量
        stats: dict[str, tuple[float, float]] = {}
        for key, val in values.items():
            stats[key] = (val, 1.0)  # 默认 std=1.0
        reference = stats

    # Z-score 标准化
    standardized: dict[str, float] = {}
    for key, val in values.items():
        if key in reference:
            mean, std = reference[key]
            if std > 0:
                standardized[f"{key}_zscore"] = (val - mean) / std
            else:
                standardized[f"{key}_zscore"] = 0.0
        else:
            standardized[key] = val

    new_vector = FeatureVector(
        observed_at=vector.observed_at,
        values=standardized,
        feature_version=vector.feature_version,
    )

    return FeatureSet(
        equipment_id=features.equipment_id,
        observed_at=features.observed_at,
        feature_version=features.feature_version,
        vectors=(new_vector,),
        sensor_ids=features.sensor_ids,
        window_seconds=features.window_seconds,
        sha256=features.sha256,
    )


# ---------------------------------------------------------------------------
# 数据重组
# ---------------------------------------------------------------------------


def merge_feature_sets(
    sets: Iterator[FeatureSet],
) -> FeatureSet:
    """合并多个特征集。

    参数:
        sets: 特征集迭代器

    返回:
        FeatureSet 合并后的特征集
    """
    sets_list = list(sets)
    if not sets_list:
        return FeatureSet.empty("unknown")

    first = sets_list[0]
    merged_values: dict[str, float] = {}
    sensor_ids: set[str] = set()

    for fs in sets_list:
        for vector in fs.vectors:
            for key, val in vector.values.items():
                # 使用前缀区分不同时间窗口
                merged_values[f"{fs.observed_at.isoformat()}_{key}"] = val
        sensor_ids.update(fs.sensor_ids)

    new_vector = FeatureVector(
        observed_at=first.observed_at,
        values=merged_values,
        feature_version=first.feature_version,
    )

    return FeatureSet(
        equipment_id=first.equipment_id,
        observed_at=first.observed_at,
        feature_version=first.feature_version,
        vectors=(new_vector,),
        sensor_ids=tuple(sensor_ids),
        window_seconds=sum(fs.window_seconds for fs in sets_list),
        sha256=first.sha256,
    )
