"""数据集发布规则单测（D-08、ADR-0007 §6）。"""

from __future__ import annotations

import pytest

from nom.application.dataset_publish import (
    SUPPORTED_SCHEMA_MAJOR,
    ensure_supported_schema,
    schema_major,
    target_parquet_name,
    validate_equipment_id,
)

pytestmark = pytest.mark.unit


class TestValidateEquipmentId:
    def test_accepts_ascii(self) -> None:
        assert validate_equipment_id("PUMP_01") == "PUMP_01"
        assert validate_equipment_id("RCP-1A.2") == "RCP-1A.2"

    @pytest.mark.parametrize(
        "bad",
        ["", "../evil", "泵", "a/b", "a\\b", " a", "a b", "-leading"],
    )
    def test_rejects_unsafe(self, bad: str) -> None:
        with pytest.raises(ValueError, match="非法 equipment_id"):
            validate_equipment_id(bad)


def test_target_parquet_name() -> None:
    assert target_parquet_name("PUMP") == "PUMP.parquet"


def test_schema_major() -> None:
    assert schema_major("1.0.0") == 1
    assert schema_major("2.3") == 2
    with pytest.raises(ValueError, match="非法 schema_version"):
        schema_major("v1")


def test_ensure_supported_schema() -> None:
    assert SUPPORTED_SCHEMA_MAJOR == 1
    ensure_supported_schema("1.0.0")
    with pytest.raises(ValueError, match="高于程序支持"):
        ensure_supported_schema("2.0.0")
