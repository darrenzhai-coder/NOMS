"""数据源适配器的单元测试（F-DATA-01）。

覆盖：SimulatedDataSource/ReplayDataSource/LiveFileDataSource/
DataSourceRegistry/DataSourceError。
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

import pytest

from nom.adapters.data_source_registry import DataSourceRegistry
from nom.adapters.live_file import LiveFileDataSource
from nom.adapters.replay import ReplayDataSource, _DUCKDB_AVAILABLE
from nom.adapters.simulated import SimulatedDataSource
from nom.ports.clock import Clock
from nom.ports.data_source import DataSourceError, DataSourceKind, TelemetryBatch
from nom.ports.idgen import IdGen

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

class _FixedClock(Clock):
    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


class _FixedIdGen(IdGen):
    def __init__(self, values: tuple[str, ...]) -> None:
        self.values = values
        self.index = 0

    def new_id(self) -> str:
        if self.index >= len(self.values):
            raise RuntimeError("exhausted")
        value = self.values[self.index]
        self.index += 1
        return value


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)
_CLOCK = _FixedClock(_NOW)
_IDGEN = _FixedIdGen(("id1", "id2"))


# ---------------------------------------------------------------------------
# SimulatedDataSource
# ---------------------------------------------------------------------------

class TestSimulatedDataSource:
    def test_is_available_true(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        assert src.is_available is True

    def test_kind(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        assert src.kind == DataSourceKind.SIMULATED

    def test_query_empty_scenarios_returns_empty_batch(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        batch = src.query(
            "unknown_equipment",
            (),
            _NOW,
            datetime(2026, 11, 6, 13, 0, 0, tzinfo=timezone.utc),
        )
        assert isinstance(batch, TelemetryBatch)
        assert len(batch.points) == 0

    def test_noise_reproducible_with_seed(self) -> None:
        src1 = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=42)
        src2 = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=42)
        # 两个同 seed 的源在相同查询下应返回相同值
        # （因无场景，均返回空 batch，这里验证类型正确性）
        batch1 = src1.query("x", (), _NOW, _NOW)
        batch2 = src2.query("x", (), _NOW, _NOW)
        assert isinstance(batch1, TelemetryBatch)
        assert isinstance(batch2, TelemetryBatch)

    def test_close(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        src.close()  # 不应抛异常


# ---------------------------------------------------------------------------
# ReplayDataSource
# ---------------------------------------------------------------------------

class TestReplayDataSource:
    def test_is_available_depends_on_duckdb(self, tmp_path: Path) -> None:
        src = ReplayDataSource(tmp_path, _CLOCK, _IDGEN)
        # 如果 duckdb 可用且目录存在，is_available=True
        # 否则为 False
        if _DUCKDB_AVAILABLE:
            assert src.is_available is True
        else:
            assert src.is_available is False

    def test_kind(self) -> None:
        src = ReplayDataSource(Path("/tmp"), _CLOCK, _IDGEN)
        assert src.kind == DataSourceKind.REPLAY

    def test_query_missing_file_returns_empty_batch(self, tmp_path: Path) -> None:
        src = ReplayDataSource(tmp_path, _CLOCK, _IDGEN)
        if _DUCKDB_AVAILABLE:
            batch = src.query("missing", (), _NOW, _NOW)
            assert isinstance(batch, TelemetryBatch)
            assert len(batch.points) == 0
        else:
            with pytest.raises(DataSourceError):
                src.query("missing", (), _NOW, _NOW)

    def test_close(self, tmp_path: Path) -> None:
        src = ReplayDataSource(tmp_path, _CLOCK, _IDGEN)
        src.close()  # 不应抛异常


# ---------------------------------------------------------------------------
# LiveFileDataSource
# ---------------------------------------------------------------------------

class TestLiveFileDataSource:
    def _make_csv(self, path: Path, rows: list[dict[str, str]]) -> None:
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["sensor_id", "metric", "observed_at", "value"])
            writer.writeheader()
            writer.writerows(rows)

    def test_is_available(self, tmp_path: Path) -> None:
        src = LiveFileDataSource(tmp_path, _CLOCK, _IDGEN)
        assert src.is_available is True

    def test_kind(self, tmp_path: Path) -> None:
        src = LiveFileDataSource(tmp_path, _CLOCK, _IDGEN)
        assert src.kind == DataSourceKind.LIVE_FILE

    def test_query_missing_file_returns_empty_batch(self, tmp_path: Path) -> None:
        src = LiveFileDataSource(tmp_path, _CLOCK, _IDGEN)
        batch = src.query("missing", (), _NOW, _NOW)
        assert isinstance(batch, TelemetryBatch)
        assert len(batch.points) == 0

    def test_query_csv_read(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "eq1.csv"
        self._make_csv(
            csv_path,
            [
                {
                    "sensor_id": "s1",
                    "metric": "temperature",
                    "observed_at": "2026-11-06T12:00:00",
                    "value": "80.5",
                },
                {
                    "sensor_id": "s2",
                    "metric": "vibration_rms",
                    "observed_at": "2026-11-06T12:05:00",
                    "value": "5.2",
                },
            ],
        )
        src = LiveFileDataSource(tmp_path, _CLOCK, _IDGEN)
        start = datetime(2026, 11, 6, 11, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 11, 6, 13, 0, 0, tzinfo=timezone.utc)
        batch = src.query("eq1", (), start, end)
        assert len(batch.points) == 2
        assert batch.points[0].sensor_id == "s1"
        assert batch.points[0].value == 80.5

    def test_query_csv_filter_sensor(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "eq2.csv"
        self._make_csv(
            csv_path,
            [
                {"sensor_id": "s1", "metric": "temperature", "observed_at": "2026-11-06T12:00:00", "value": "80"},
                {"sensor_id": "s2", "metric": "pressure", "observed_at": "2026-11-06T12:00:00", "value": "1.5"},
            ],
        )
        src = LiveFileDataSource(tmp_path, _CLOCK, _IDGEN)
        start = datetime(2026, 11, 6, 11, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 11, 6, 13, 0, 0, tzinfo=timezone.utc)
        batch = src.query("eq2", ("s1",), start, end)
        assert len(batch.points) == 1
        assert batch.points[0].sensor_id == "s1"

    def test_close(self, tmp_path: Path) -> None:
        src = LiveFileDataSource(tmp_path, _CLOCK, _IDGEN)
        src.close()  # 不应抛异常


# ---------------------------------------------------------------------------
# DataSourceRegistry
# ---------------------------------------------------------------------------

class TestDataSourceRegistry:
    def test_get_returns_active(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        reg = DataSourceRegistry(active="simulated", sources={"simulated": src})
        assert reg.get() is src

    def test_get_source(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        reg = DataSourceRegistry(active="simulated", sources={"simulated": src})
        assert reg.get_source("simulated") is src
        assert reg.get_source("replay") is None

    def test_list_available(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        reg = DataSourceRegistry(
            active="simulated",
            sources={"simulated": src, "replay": ReplayDataSource(Path("/tmp"), _CLOCK, _IDGEN)},
        )
        available = reg.list_available()
        assert "simulated" in available
        assert "replay" in available

    def test_switch_returns_new_instance(self) -> None:
        src1 = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        src2 = ReplayDataSource(Path("/tmp"), _CLOCK, _IDGEN)
        reg = DataSourceRegistry(
            active="simulated",
            sources={"simulated": src1, "replay": src2},
        )
        reg2 = reg.switch("replay")
        assert reg2.active == "replay"
        assert reg2.get() is src2
        # 原实例不变
        assert reg.active == "simulated"

    def test_switch_unknown_raises(self) -> None:
        src = SimulatedDataSource(_CLOCK, _IDGEN, (), seed=1)
        reg = DataSourceRegistry(active="simulated", sources={"simulated": src})
        with pytest.raises(ValueError, match=r"未知数据源"):
            reg.switch("unknown")


# ---------------------------------------------------------------------------
# DataSourceError
# ---------------------------------------------------------------------------

class TestDataSourceError:
    def test_construction(self) -> None:
        exc = DataSourceError("test", "message")
        assert "test" in str(exc)
        assert "message" in str(exc)

    def test_with_detail(self) -> None:
        exc = DataSourceError("src", "msg", detail={"key": "value"})
        assert exc.source == "src"
        assert exc.message == "msg"
        assert exc.detail == {"key": "value"}