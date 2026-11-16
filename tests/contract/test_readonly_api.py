"""只读数据服务契约测试（F-DATA-02、ADR-0016）。

逐端点断言响应 schema、契约版本字段与只读语义（POST 返回 405）。
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from urllib.parse import quote

import httpx
import pytest
from fastapi import FastAPI

from nom.api.routes.readonly_data import create_readonly_data_router
from nom.application.readonly_data_service import ReadonlyDataService
from nom.ports.readonly_data import EquipmentRecord, QualityRecord, TimeSeriesPoint

pytestmark = pytest.mark.contract

_START = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
_END = datetime(2026, 11, 10, 0, 0, tzinfo=UTC)


def _q(value: datetime) -> str:
    """URL 编码 ISO 时间（``+`` 必须转义，否则会被解析为空格）。"""
    return quote(value.isoformat(), safe="")


class _StubRepo:
    def list_equipment(self, *, system_id, code, name, offset, limit):
        record = EquipmentRecord("e1", "sys", "C1", "设备一", "2026-01-01", "2026-01-01")
        return (record,), 1

    def get_equipment(self, equipment_id: str):
        if equipment_id == "e1":
            return EquipmentRecord("e1", "sys", "C1", "设备一", "2026-01-01", "2026-01-01")
        return None

    def query_time_series(self, *, equipment_id, sensor_ids, start, end, offset, limit):
        point = TimeSeriesPoint(equipment_id, "s1", "temp", start.isoformat(), 1.0, "good", "℃")
        return (point,), 1

    def query_quality(self, *, equipment_id, sensor_id, start, end, offset, limit):
        record = QualityRecord(equipment_id, "s1", start.isoformat(), "good", "")
        return (record,), 1


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(create_readonly_data_router(ReadonlyDataService(_StubRepo())))
    return app


def _get(path: str):
    async def _run():
        transport = httpx.ASGITransport(app=_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(_run())


def _post(path: str):
    async def _run():
        transport = httpx.ASGITransport(app=_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(path)

    return asyncio.run(_run())


def _assert_envelope(payload: dict) -> None:
    for key in ("code", "message", "data", "request_id", "api_version", "schema_version"):
        assert key in payload
    assert payload["api_version"] == "v1"
    assert payload["schema_version"] == "1.0"


def test_equipment_list_envelope_schema() -> None:
    response = _get("/api/v1/data/equipment")
    assert response.status_code == 200
    payload = response.json()
    _assert_envelope(payload)
    data = payload["data"]
    assert set(data) >= {"items", "total", "page", "page_size", "api_version", "schema_version"}
    assert set(data["items"][0]) == {
        "id",
        "system_id",
        "code",
        "name",
        "created_at",
        "updated_at",
    }


def test_equipment_detail_schema_and_not_found() -> None:
    response = _get("/api/v1/data/equipment/e1")
    assert response.status_code == 200
    assert set(response.json()["data"]) == {
        "id",
        "system_id",
        "code",
        "name",
        "created_at",
        "updated_at",
    }
    missing = _get("/api/v1/data/equipment/missing")
    assert missing.status_code == 200
    assert missing.json()["code"] == 404


def test_timeseries_schema() -> None:
    response = _get(f"/api/v1/data/timeseries?equipment_id=e1&start={_q(_START)}&end={_q(_END)}")
    assert response.status_code == 200
    payload = response.json()
    _assert_envelope(payload)
    assert set(payload["data"]["items"][0]) == {
        "equipment_id",
        "sensor_id",
        "metric",
        "observed_at",
        "value",
        "quality",
        "unit",
    }


def test_quality_schema() -> None:
    response = _get(f"/api/v1/data/quality?equipment_id=e1&start={_q(_START)}&end={_q(_END)}")
    assert response.status_code == 200
    payload = response.json()
    _assert_envelope(payload)
    assert set(payload["data"]["items"][0]) == {
        "equipment_id",
        "sensor_id",
        "observed_at",
        "grade",
        "reasons",
    }


def test_invalid_window_returns_bad_request_envelope() -> None:
    response = _get(f"/api/v1/data/timeseries?equipment_id=e1&start={_q(_END)}&end={_q(_START)}")
    assert response.status_code == 200
    payload = response.json()
    _assert_envelope(payload)
    assert payload["code"] == 400


def test_no_write_methods_registered() -> None:
    response = _post("/api/v1/data/equipment")
    assert response.status_code == 405


def test_openapi_contains_only_get_for_published_paths() -> None:
    schema = _app().openapi()
    paths = schema["paths"]
    assert set(paths) == {
        "/api/v1/data/equipment",
        "/api/v1/data/equipment/{equipment_id}",
        "/api/v1/data/timeseries",
        "/api/v1/data/quality",
    }
    for methods in paths.values():
        assert set(methods) <= {"get", "head"}
