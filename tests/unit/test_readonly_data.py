"""只读数据服务应用层测试（F-DATA-02、ADR-0016）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from nom.application.readonly_data_service import (
    API_VERSION,
    SCHEMA_VERSION,
    ReadonlyDataService,
    ValidationError,
)
from nom.ports.readonly_data import EquipmentRecord, QualityRecord, TimeSeriesPoint

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)


class _FakeRepo:
    def __init__(self) -> None:
        self.equipment_calls: list[dict[str, object]] = []
        self.ts_calls: list[dict[str, object]] = []
        self.quality_calls: list[dict[str, object]] = []

    def list_equipment(self, *, system_id, code, name, offset, limit):
        self.equipment_calls.append(
            {"system_id": system_id, "code": code, "name": name, "offset": offset, "limit": limit}
        )
        records = (
            EquipmentRecord("e1", "sys", "C1", "设备一", "2026-01-01", "2026-01-01"),
            EquipmentRecord("e2", "sys", "C2", "设备二", "2026-01-01", "2026-01-01"),
        )
        return records[offset : offset + limit], len(records)

    def get_equipment(self, equipment_id: str):
        if equipment_id == "e1":
            return EquipmentRecord("e1", "sys", "C1", "设备一", "2026-01-01", "2026-01-01")
        return None

    def query_time_series(self, *, equipment_id, sensor_ids, start, end, offset, limit):
        self.ts_calls.append({"sensor_ids": sensor_ids, "start": start, "end": end})
        point = TimeSeriesPoint(equipment_id, "s1", "temp", start.isoformat(), 1.0, "good", "℃")
        return (point,), 1

    def query_quality(self, *, equipment_id, sensor_id, start, end, offset, limit):
        self.quality_calls.append({"sensor_id": sensor_id})
        record = QualityRecord(equipment_id, "s1", start.isoformat(), "good", "")
        return (record,), 1


def test_meta_carries_contract_versions_and_pagination() -> None:
    service = ReadonlyDataService(_FakeRepo())
    result = service.list_equipment(page=2, page_size=1)
    meta = result.meta()
    assert meta["api_version"] == API_VERSION == "v1"
    assert meta["schema_version"] == SCHEMA_VERSION == "1.0"
    assert meta["page"] == 2
    assert meta["page_size"] == 1
    assert meta["total"] == 2
    assert len(result.items) == 1


def test_page_window_is_translated_to_offset() -> None:
    repo = _FakeRepo()
    ReadonlyDataService(repo).list_equipment(page=3, page_size=20)
    assert repo.equipment_calls[0]["offset"] == 40
    assert repo.equipment_calls[0]["limit"] == 20


def test_blank_filters_are_normalized_to_none() -> None:
    repo = _FakeRepo()
    ReadonlyDataService(repo).list_equipment(system_id="  ", code="", name=None)
    assert repo.equipment_calls[0]["system_id"] is None
    assert repo.equipment_calls[0]["code"] is None


def test_invalid_pagination_rejected() -> None:
    service = ReadonlyDataService(_FakeRepo())
    with pytest.raises(ValidationError):
        service.list_equipment(page=0)
    with pytest.raises(ValidationError):
        service.list_equipment(page_size=201)


def test_time_window_validation() -> None:
    service = ReadonlyDataService(_FakeRepo())
    with pytest.raises(ValidationError):
        service.query_time_series(equipment_id="e1", start=_NOW, end=_NOW, page=1, page_size=10)
    with pytest.raises(ValidationError):
        service.query_time_series(
            equipment_id="e1",
            start=datetime(2026, 1, 1),
            end=_NOW,
            page=1,
            page_size=10,
        )


def test_time_series_normalizes_timezone_and_sensor_filter() -> None:
    repo = _FakeRepo()
    service = ReadonlyDataService(repo)
    service.query_time_series(
        equipment_id="e1",
        sensor_ids=(" s1 ", ""),
        start=_NOW - timedelta(hours=1),
        end=_NOW,
    )
    assert repo.ts_calls[0]["sensor_ids"] == ("s1",)
    assert repo.ts_calls[0]["start"].tzinfo is not None


def test_get_equipment_returns_none_when_missing() -> None:
    service = ReadonlyDataService(_FakeRepo())
    assert service.get_equipment("missing") is None
    assert service.get_equipment("e1") is not None


def test_quality_query_passes_sensor_filter() -> None:
    repo = _FakeRepo()
    service = ReadonlyDataService(repo)
    result = service.query_quality(
        equipment_id="e1",
        sensor_id="s1",
        start=_NOW - timedelta(hours=1),
        end=_NOW,
    )
    assert result.total == 1
    assert repo.quality_calls[0]["sensor_id"] == "s1"
