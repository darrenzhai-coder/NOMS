"""数据集生成应用服务（F-DATA-03、ADR-0007 §5）。

纯内存实现：不读写文件、不导入 pyarrow，只把场景规格转换为
``domain.dataset`` 值对象，并提供 Parquet 行视图。

非确定性输入（``seed``、``epoch_start``）必须由调用方显式提供：

- ``epoch_start`` 来自场景 YAML，本模块**不使用运行时时刻**；
- 调用方未提供 ``epoch_start`` 时直接报错，避免隐式使用 ``datetime.now()``，
  同时也避免了在 ADR 未定义默认值时自行发明业务规则。
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from nom.domain.dataset import (
    QUALITY_VALUES,
    DataPoint,
    DatasetManifest,
    GeneratedDataset,
)
from nom.domain.scenario import ScenarioKind, ScenarioSpec
from nom.ports.dataset_writer import ParquetRow, validate_scenario_id

__all__ = ["SCHEMA_VERSION", "DEFAULT_QUALITY", "generate_dataset", "to_parquet_rows"]

#: 首版数据集 schema 版本（ADR-0007 §1）。
SCHEMA_VERSION = "1.0.0"

#: 场景未显式声明 ``quality`` 时的默认值（ADR-0007 §5）。
DEFAULT_QUALITY = "good"


# ---------------------------------------------------------------------------
# 时间与质量位辅助
# ---------------------------------------------------------------------------

def _require_epoch(value: datetime | None) -> datetime:
    """校验并归一化为 UTC 时间；缺失时失败而不是取运行时刻。"""
    if value is None:
        raise ValueError(
            "epoch_start 必须由调用方提供（来自场景 YAML），禁止使用运行时刻"
        )
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("epoch_start 必须带时区（UTC ISO 8601）")
    return value.astimezone(UTC)


def _require_quality(quality: str) -> str:
    if quality not in QUALITY_VALUES:
        raise ValueError(
            f"非法 quality: {quality!r}，允许值：{sorted(QUALITY_VALUES)}"
        )
    return quality


def _format_utc(value: datetime) -> str:
    """格式化为 ``2026-01-01T00:00:00Z`` 形式的 UTC ISO 8601。"""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------------------
# 采样与行视图
# ---------------------------------------------------------------------------

def _sample_times(duration_seconds: int, interval_seconds: int) -> list[float]:
    """返回 ``[0, interval, 2*interval, ...)`` 且严格小于 duration 的采样时刻。"""
    times: list[float] = []
    t = 0
    while t < duration_seconds:
        times.append(float(t))
        t += interval_seconds
    return times


def _build_points(
    scenario: ScenarioSpec,
    seed: int,
    quality: str,
) -> tuple[DataPoint, ...]:
    """按场景生成 normal 数据点；每个测点使用独立 RNG。"""
    points: list[DataPoint] = []
    equipment_id = scenario.equipment_model
    seen_sensor_ids: dict[str, str] = {}
    for sensor in scenario.sensors:
        # 与 simulated 适配器保持同一命名约定，避免后续回放/质量门对不齐。
        sensor_id = f"{equipment_id}_{sensor.metric.value}"
        if sensor_id in seen_sensor_ids:
            raise ValueError(
                f"重复 sensor_id：{sensor_id}（metric={sensor.metric.value}；"
                f"已由 metric={seen_sensor_ids[sensor_id]} 使用）"
            )
        seen_sensor_ids[sensor_id] = sensor.metric.value
        # 正常基线必须由场景 YAML 显式声明，禁止用代码量程中点。
        baseline = sensor.baseline
        if baseline is None:
            raise ValueError(
                f"测点 {sensor_id}（metric={sensor.metric.value}）缺少 baseline；"
                "正常基线必须来自场景 YAML，禁止使用代码量程中点"
            )
        # 每个测点派生独立 RNG；禁止全局 random（C-ARCH-04）。
        rng = random.Random(seed ^ sensor.noise_seed)
        for t_seconds in _sample_times(
            scenario.duration_seconds,
            sensor.sampling_interval_seconds,
        ):
            noisy = baseline + rng.gauss(0.0, sensor.noise_amplitude)
            value = min(max(noisy, sensor.range_min), sensor.range_max)
            points.append(
                DataPoint(
                    equipment_id=equipment_id,
                    sensor_id=sensor_id,
                    metric=sensor.metric,
                    t_seconds=t_seconds,
                    value=value,
                    is_anomalous=False,
                    fault_mode_code=None,
                    degradation=0.0,
                    quality=quality,
                )
            )
    return tuple(points)


def _build_rows(
    points: tuple[DataPoint, ...],
    epoch_start: datetime,
) -> tuple[ParquetRow, ...]:
    """把数据点展开为 ADR-0007 §1 规定的 7 列行视图。"""
    rows: list[ParquetRow] = []
    for point in points:
        rows.append(
            ParquetRow(
                equipment_id=point.equipment_id,
                sensor_id=point.sensor_id,
                metric=point.metric.value,
                observed_at=_format_utc(
                    epoch_start + timedelta(seconds=point.t_seconds)
                ),
                value=float(point.value),
                quality=point.quality,
                unit=point.metric.unit(),
            )
        )
    return tuple(rows)


def _rows_sha256(rows: tuple[ParquetRow, ...]) -> str:
    """对规范化行内容计算 SHA-256（稳定键序、无空白差异）。"""
    canonical = json.dumps(
        [asdict(row) for row in rows],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 公开接口
# ---------------------------------------------------------------------------

def generate_dataset(
    scenario: ScenarioSpec,
    seed: int,
    *,
    epoch_start: datetime | None = None,
    quality: str = DEFAULT_QUALITY,
    schema_version: str = SCHEMA_VERSION,
) -> GeneratedDataset:
    """生成 normal 场景的内存数据集。

    Args:
        scenario: 场景规格；首版调用方须保证 ``kind == normal``。
        seed: 固定随机种子；同一场景与种子必须得到相同结果。
        epoch_start: 场景 YAML 中的固定 UTC 起始时刻，**必填**。
        quality: 写入每个数据点的质量位，默认 ``good``。
        schema_version: 写入 manifest 的 schema 版本，默认 ``1.0.0``。

    Raises:
        ValueError: 场景非 ``normal``、``scenario.id`` 非法、``epoch_start``
            缺失/无时区、``quality`` 非法、``seed`` 非整数或
            ``schema_version`` 为空。
    """
    # 首版只实现 normal 场景；其余类型的生成规则待业务确认（M-03）。
    if scenario.kind != ScenarioKind.NORMAL:
        raise ValueError(
            f"首版仅支持 kind=normal 场景，实际为 kind={scenario.kind.value!r}"
        )
    validate_scenario_id(scenario.id)
    if not isinstance(seed, int):
        raise ValueError("seed 必须为整数")
    if not schema_version:
        raise ValueError("schema_version 不能为空")
    epoch = _require_epoch(epoch_start)
    quality = _require_quality(quality)

    points = _build_points(scenario, seed, quality)
    rows = _build_rows(points, epoch)
    manifest = DatasetManifest(
        version=schema_version,
        generated_at=epoch,
        seed=seed,
        scenario_ids=(scenario.id,),
        equipment_ids=(scenario.equipment_model,),
        total_points=len(points),
        fault_modes=(),
        sha256=_rows_sha256(rows),
    )
    return GeneratedDataset(manifest=manifest, points=points, labels=())


def to_parquet_rows(
    dataset: GeneratedDataset,
    scenario: ScenarioSpec,
    epoch_start: datetime,
) -> tuple[ParquetRow, ...]:
    """把内存数据集展开为 Parquet 行视图（7 列，顺序固定）。

    ``observed_at = epoch_start + t_seconds``，以 UTC ``...Z`` 字符串表示。
    ``scenario`` 用于校验数据集清单与场景的一致性，不读取运行时刻。
    返回 ``ParquetRow`` 值对象，跨层不传递裸 dict（C-ARCH-03）。
    """
    if dataset.manifest.scenario_ids and scenario.id not in dataset.manifest.scenario_ids:
        raise ValueError(
            f"数据集清单与场景不一致：scenario.id={scenario.id!r}，"
            f"manifest.scenario_ids={dataset.manifest.scenario_ids!r}"
        )
    return _build_rows(dataset.points, _require_epoch(epoch_start))