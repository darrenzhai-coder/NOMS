"""``GET /api/data-catalog`` 组件测试（F-DATA-04）。"""

from __future__ import annotations

import socket
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.api.app import create_app
from nom.application.config import AppConfig, PlatformConfig, Settings
from nom.domain.data_classification import (
    DataCategory,
    DataClassificationCatalog,
    StorageField,
    StorageObjectObservation,
    StorageRule,
)


def _loopback_available() -> bool:
    try:
        left, right = socket.socketpair()
    except OSError:
        return False
    left.close()
    right.close()
    return True


pytestmark = [
    pytest.mark.component,
    pytest.mark.anyio,
    pytest.mark.skipif(
        not _loopback_available(),
        reason="当前沙箱禁止回环套接字，HTTP 组件测试需在允许本机网络的环境执行",
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _Probe:
    def probe(self, rule: StorageRule) -> tuple[StorageObjectObservation, ...]:
        fields = tuple(field.name for field in rule.fields if field.required)
        return (
            StorageObjectObservation(name=f"{rule.category.value}-object", observed_fields=fields),
        )


def _catalog() -> DataClassificationCatalog:
    return DataClassificationCatalog(
        version="9.9.9",
        rules=(
            StorageRule(
                category=DataCategory.TIME_SERIES,
                name="时序数据",
                storage_form="Parquet",
                locator="<data_dir>/ts",
                scope=("*.parquet",),
                fields=(
                    StorageField(
                        "quality",
                        "TEXT",
                        allowed_values=("good", "suspect", "bad", "missing", "unknown"),
                    ),
                ),
                requires_quality=True,
            ),
            StorageRule(
                category=DataCategory.STRUCTURED,
                name="结构化数据",
                storage_form="SQLite",
                locator="<data_dir>/db",
                scope=("users",),
                fields=(StorageField("id", "TEXT"),),
            ),
            StorageRule(
                category=DataCategory.UNSTRUCTURED,
                name="非结构化数据",
                storage_form="文件",
                locator="<data_dir>/objects",
                scope=("objects",),
                fields=(StorageField("sha256", "TEXT"),),
            ),
        ),
    )


def _app(tmp_path: Path, *, with_catalog: bool) -> FastAPI:
    settings = Settings(
        platform=PlatformConfig(data_dir=tmp_path),
        app=AppConfig(),
    )
    return create_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        data_catalog=(_catalog(), _Probe()) if with_catalog else None,
    )


async def _get(app: FastAPI, path: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


async def test_data_catalog_returns_three_categories(tmp_path: Path) -> None:
    response = await _get(_app(tmp_path, with_catalog=True), "/api/data-catalog")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 200
    data = body["data"]
    assert data["ok"] is True
    assert data["version"] == "9.9.9"
    assert [entry["code"] for entry in data["entries"]] == [
        "time_series",
        "structured",
        "unstructured",
    ]
    assert data["entries"][0]["requires_quality"] is True
    assert data["entries"][0]["declared_fields"][0]["allowed_values"] == [
        "good",
        "suspect",
        "bad",
        "missing",
        "unknown",
    ]


async def test_data_catalog_not_mounted_without_injection(tmp_path: Path) -> None:
    response = await _get(_app(tmp_path, with_catalog=False), "/api/data-catalog")
    assert response.status_code == 404
