"""D-08 端到端：生成 -> 发布 -> 回放（ADR-0007 §2/§6）。

验证生成侧产物经发布步骤后，能被 ``ReplayDataSource`` 按
``<equipment_id>.parquet`` 读取，且质量位透传、``quality_source="present"``。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from nom.adapters.dataset_publisher import FilesystemDatasetPublisher
from nom.adapters.parquet_dataset_writer import ParquetDatasetWriter
from nom.adapters.replay import ReplayDataSource
from nom.application.dataset_generation import generate_dataset
from nom.domain.scenario import Metric, ScenarioKind, ScenarioSpec, SensorSpec
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen

pytestmark = pytest.mark.component

_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)


class _FixedClock(Clock):
    def now_utc(self) -> datetime:
        return _EPOCH


class _FixedIdGen(IdGen):
    def new_id(self) -> str:
        return "fixed-id"


def _scenario() -> ScenarioSpec:
    return ScenarioSpec(
        id="normal_pump",
        kind=ScenarioKind.NORMAL,
        name_zh="端到端测试",
        description="生成-发布-回放",
        equipment_model="PUMP",
        duration_seconds=300,
        fault_mode_code=None,
        sensors=(
            SensorSpec.from_metric(
                Metric.VIBRATION_RMS,
                sampling_interval_seconds=60,
                noise_amplitude=0.05,
                noise_seed=7,
                baseline=2.8,
            ),
        ),
        params={"timescale": 3600.0},
    )


def test_generate_publish_replay_roundtrip(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    pytest.importorskip("duckdb")

    generated = tmp_path / "generated"
    runtime = tmp_path / "ts"
    scenario = _scenario()

    dataset = generate_dataset(scenario, seed=42, epoch_start=_EPOCH)
    ParquetDatasetWriter().write(dataset, scenario, generated)

    result = FilesystemDatasetPublisher().publish(generated, runtime)
    assert result.target_parquet == runtime / "PUMP.parquet"

    source = ReplayDataSource(runtime, _FixedClock(), _FixedIdGen())
    batch = source.query(
        "PUMP",
        (),
        _EPOCH,
        _EPOCH + timedelta(seconds=300),
    )

    assert len(batch.points) == 5
    assert batch.quality_source == "present"
    assert all(point.quality == "good" for point in batch.points)
    assert all(point.sensor_id == "PUMP_vibration_rms" for point in batch.points)
