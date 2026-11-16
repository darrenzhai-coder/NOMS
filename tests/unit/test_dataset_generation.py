"""F-DATA-03 数据集生成应用层单元测试。

覆盖：行数可预期、同种子确定性、7 列齐全、质量位取值、observed_at 映射、
normal 场景无故障标记、非 normal / 重复 sensor_id / 非法 scenario.id 拒绝、
非法 quality / 缺失 epoch 报错，以及 FakeWriter 契约。不依赖 pyarrow。
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nom.application.dataset_generation import generate_dataset, to_parquet_rows
from nom.domain.dataset import QUALITY_VALUES
from nom.domain.scenario import Metric, ScenarioKind, ScenarioSpec, SensorSpec
from nom.ports.dataset_writer import DatasetWriter, DatasetWriteResult, FileDigest

pytestmark = pytest.mark.unit

_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
_COLUMNS = {
    "equipment_id",
    "sensor_id",
    "metric",
    "observed_at",
    "value",
    "quality",
    "unit",
}


def _sensor(
    metric: Metric,
    noise_seed: int,
    amplitude: float = 0.2,
    baseline: float = 2.8,
) -> SensorSpec:
    return SensorSpec.from_metric(
        metric,
        sampling_interval_seconds=60,
        noise_amplitude=amplitude,
        noise_seed=noise_seed,
        baseline=baseline,
    )


def _scenario(
    *,
    scenario_id: str = "normal_pump",
    kind: ScenarioKind = ScenarioKind.NORMAL,
    fault_mode_code: str | None = None,
    duration_seconds: int = 180,
    sensors: tuple[SensorSpec, ...] | None = None,
) -> ScenarioSpec:
    return ScenarioSpec(
        id=scenario_id,
        kind=kind,
        name_zh="泵机组正常工况",
        description="单元测试用 normal 场景",
        equipment_model="PUMP",
        duration_seconds=duration_seconds,
        fault_mode_code=fault_mode_code,
        sensors=sensors
        or (
            _sensor(Metric.VIBRATION_RMS, 1001),
            _sensor(Metric.TEMPERATURE, 1002, amplitude=0.5),
        ),
        params={},
    )


# ---------------------------------------------------------------------------
# 行数与确定性
# ---------------------------------------------------------------------------


def test_row_count_is_predictable() -> None:
    dataset = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    # duration=180 / interval=60 -> 3 个时刻；2 个测点 -> 6 行。
    assert dataset.size() == 6
    assert dataset.manifest.total_points == 6


def test_interval_not_dividing_duration_uses_open_end() -> None:
    dataset = generate_dataset(_scenario(duration_seconds=100), 42, epoch_start=_EPOCH)
    # 100 / 60 -> t=0, 60 两个时刻；2 个测点 -> 4 行；不含 t=100。
    assert dataset.size() == 4


def test_same_seed_is_byte_deterministic() -> None:
    first = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    second = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    assert first.manifest.sha256 == second.manifest.sha256
    assert [p.value for p in first.points] == [p.value for p in second.points]
    assert len(first.manifest.sha256) == 64


def test_different_seed_changes_values() -> None:
    first = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    second = generate_dataset(_scenario(), 43, epoch_start=_EPOCH)
    assert [p.value for p in first.points] != [p.value for p in second.points]


def test_manifest_fields() -> None:
    dataset = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    manifest = dataset.manifest
    assert manifest.version == "1.0.0"
    assert manifest.seed == 42
    assert manifest.scenario_ids == ("normal_pump",)
    assert manifest.equipment_ids == ("PUMP",)
    assert manifest.fault_modes == ()
    assert manifest.generated_at == _EPOCH


# ---------------------------------------------------------------------------
# 行视图与质量位
# ---------------------------------------------------------------------------


def test_rows_have_exactly_seven_columns() -> None:
    dataset = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    rows = to_parquet_rows(dataset, _scenario(), _EPOCH)
    assert len(rows) == dataset.size()
    for row in rows:
        assert set(asdict(row)) == _COLUMNS


def test_quality_values_are_legal() -> None:
    dataset = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    assert all(point.quality in QUALITY_VALUES for point in dataset.points)
    assert all(point.quality == "good" for point in dataset.points)
    rows = to_parquet_rows(dataset, _scenario(), _EPOCH)
    assert all(row.quality in QUALITY_VALUES for row in rows)


def test_observed_at_maps_from_epoch_start() -> None:
    dataset = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    rows = to_parquet_rows(dataset, _scenario(), _EPOCH)
    assert rows[0].observed_at == "2026-01-01T00:00:00Z"
    assert rows[1].observed_at == "2026-01-01T00:01:00Z"
    assert rows[2].observed_at == "2026-01-01T00:02:00Z"
    # 第二个测点重新从 t=0 开始。
    assert rows[3].sensor_id == "PUMP_temperature"
    assert rows[3].observed_at == "2026-01-01T00:00:00Z"


def test_rows_carry_metric_and_unit() -> None:
    dataset = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    rows = to_parquet_rows(dataset, _scenario(), _EPOCH)
    assert rows[0].metric == "vibration_rms"
    assert rows[0].unit == "mm/s RMS"
    assert rows[0].equipment_id == "PUMP"


def test_normal_scenario_has_no_fault_marker() -> None:
    dataset = generate_dataset(_scenario(), 42, epoch_start=_EPOCH)
    assert all(point.is_anomalous is False for point in dataset.points)
    assert all(point.fault_mode_code is None for point in dataset.points)
    assert all(point.degradation == 0.0 for point in dataset.points)


# ---------------------------------------------------------------------------
# 正常基线（baseline）
# ---------------------------------------------------------------------------


def test_zero_noise_value_equals_baseline() -> None:
    sensor = SensorSpec.from_metric(
        Metric.VIBRATION_RMS,
        sampling_interval_seconds=60,
        noise_amplitude=0.0,
        noise_seed=1001,
        baseline=2.8,
    )
    dataset = generate_dataset(
        _scenario(duration_seconds=180, sensors=(sensor,)),
        42,
        epoch_start=_EPOCH,
    )
    assert [point.value for point in dataset.points] == [2.8, 2.8, 2.8]


def test_values_fluctuate_around_baseline() -> None:
    sensor = SensorSpec.from_metric(
        Metric.VIBRATION_RMS,
        sampling_interval_seconds=60,
        noise_amplitude=0.2,
        noise_seed=1001,
        baseline=2.8,
    )
    dataset = generate_dataset(
        _scenario(duration_seconds=3600, sensors=(sensor,)),
        42,
        epoch_start=_EPOCH,
    )
    values = [point.value for point in dataset.points]
    assert len(values) == 60
    assert all(2.8 - 1.0 <= value <= 2.8 + 1.0 for value in values)
    assert abs(sum(values) / len(values) - 2.8) < 0.2


def test_values_are_clamped_to_metric_range() -> None:
    sensor = SensorSpec.from_metric(
        Metric.VIBRATION_RMS,
        sampling_interval_seconds=60,
        noise_amplitude=100.0,
        noise_seed=1,
        baseline=49.0,
    )
    dataset = generate_dataset(
        _scenario(duration_seconds=3600, sensors=(sensor,)),
        42,
        epoch_start=_EPOCH,
    )
    values = [point.value for point in dataset.points]
    assert all(0.0 <= value <= 50.0 for value in values)
    assert max(values) == 50.0


def test_missing_baseline_is_rejected() -> None:
    sensor = SensorSpec.from_metric(
        Metric.VIBRATION_RMS,
        sampling_interval_seconds=60,
        noise_amplitude=0.1,
        noise_seed=1,
    )
    with pytest.raises(ValueError, match="baseline") as exc_info:
        generate_dataset(
            _scenario(sensors=(sensor,)),
            42,
            epoch_start=_EPOCH,
        )
    message = str(exc_info.value)
    assert "PUMP_vibration_rms" in message
    assert "vibration_rms" in message


# ---------------------------------------------------------------------------
# 首版场景约束（M-03/M-04/M-05）
# ---------------------------------------------------------------------------


def test_non_normal_kind_is_rejected() -> None:
    scenario = _scenario(kind=ScenarioKind.GRADUAL, fault_mode_code="BEARING_WEAR")
    with pytest.raises(ValueError, match="normal") as exc_info:
        generate_dataset(scenario, 42, epoch_start=_EPOCH)
    assert "gradual" in str(exc_info.value)


def test_duplicate_sensor_id_is_rejected() -> None:
    sensors = (
        _sensor(Metric.VIBRATION_RMS, 1001),
        _sensor(Metric.VIBRATION_RMS, 1002),
    )
    with pytest.raises(ValueError, match="重复 sensor_id") as exc_info:
        generate_dataset(_scenario(sensors=sensors), 42, epoch_start=_EPOCH)
    message = str(exc_info.value)
    assert "PUMP_vibration_rms" in message
    assert "vibration_rms" in message


@pytest.mark.parametrize(
    "scenario_id",
    ["Bad/Id", "", "-leading", "UPPER", "a" * 65],
)
def test_invalid_scenario_id_is_rejected(scenario_id: str) -> None:
    with pytest.raises(ValueError, match="scenario.id"):
        generate_dataset(_scenario(scenario_id=scenario_id), 42, epoch_start=_EPOCH)


# ---------------------------------------------------------------------------
# 输入校验
# ---------------------------------------------------------------------------


def test_invalid_quality_is_rejected() -> None:
    with pytest.raises(ValueError, match="quality"):
        generate_dataset(_scenario(), 42, epoch_start=_EPOCH, quality="degraded")


def test_missing_epoch_start_is_rejected() -> None:
    with pytest.raises(ValueError, match="epoch_start"):
        generate_dataset(_scenario(), 42)


def test_naive_epoch_start_is_rejected() -> None:
    with pytest.raises(ValueError, match="时区"):
        generate_dataset(
            _scenario(),
            42,
            epoch_start=datetime(2026, 1, 1),  # noqa: DTZ001
        )


# ---------------------------------------------------------------------------
# 端口契约（内存 FakeWriter）
# ---------------------------------------------------------------------------


class FakeWriter:
    """内存写入器：只记录调用并返回确定性摘要。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def write(
        self,
        dataset,
        scenario: ScenarioSpec,
        out_dir: Path,
    ) -> DatasetWriteResult:
        rows = to_parquet_rows(dataset, scenario, dataset.manifest.generated_at)
        self.calls.append((scenario.id, len(rows)))
        return DatasetWriteResult(
            files=(FileDigest(path="fake.parquet", sha256="a" * 64, rows=len(rows)),),
            total_rows=len(rows),
        )


def test_fake_writer_satisfies_protocol() -> None:
    writer = FakeWriter()
    assert isinstance(writer, DatasetWriter)


def test_application_result_can_be_handed_to_writer(tmp_path: Path) -> None:
    scenario = _scenario()
    dataset = generate_dataset(scenario, 42, epoch_start=_EPOCH)
    writer = FakeWriter()
    result = writer.write(dataset, scenario, tmp_path)
    assert result.total_rows == 6
    assert writer.calls == [("normal_pump", 6)]
