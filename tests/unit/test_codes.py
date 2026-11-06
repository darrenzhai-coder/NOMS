"""EquipmentCode / 编码序列 / 枚举值对象的单元测试。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

from nom.domain.codes import (
    EquipmentCode,
    EquipmentCodeGenerator,
    EquipmentStatus,
    SensorStatus,
    SiteCode,
    SystemCode,
    SystemKind,
)
from nom.ports.idgen import IdGen

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------

class TestEquipmentStatus:
    def test_values(self) -> None:
        assert set(EquipmentStatus) == {
            EquipmentStatus.ONLINE,
            EquipmentStatus.MAINTENANCE,
            EquipmentStatus.RETIRED,
            EquipmentStatus.DECOMMISSIONED,
        }

    def test_str_enum(self) -> None:
        assert isinstance(EquipmentStatus.ONLINE, str)
        assert EquipmentStatus.ONLINE == "online"


class TestSensorStatus:
    def test_values(self) -> None:
        assert set(SensorStatus) == {
            SensorStatus.ACTIVE,
            SensorStatus.DISABLED,
            SensorStatus.FAULTY,
        }


class TestSystemKind:
    def test_values(self) -> None:
        assert set(SystemKind) == {
            SystemKind.PUMP,
            SystemKind.VALVE,
            SystemKind.MOTOR,
            SystemKind.HEAT_EXCHANGER,
            SystemKind.TANK,
            SystemKind.PIPE,
            SystemKind.OTHER,
        }


# ---------------------------------------------------------------------------
# 编码值对象
# ---------------------------------------------------------------------------

class TestEquipmentCode:
    def test_from_raw_valid(self) -> None:
        code = EquipmentCode.from_raw("SP-0001")
        assert code.prefix == "SP"
        assert code.seq == 1
        assert code.raw == "SP-0001"
        assert str(code) == "SP-0001"

    def test_from_raw_invalid_format(self) -> None:
        with pytest.raises(ValueError):
            EquipmentCode.from_raw("SP0001")

    def test_from_raw_non_ascii(self) -> None:
        with pytest.raises(ValueError):
            EquipmentCode.from_raw("中-0001")

    def test_from_raw_zero_seq(self) -> None:
        with pytest.raises(ValueError):
            EquipmentCode.from_raw("SP-0000")

    def test_from_raw_negative_seq(self) -> None:
        with pytest.raises(ValueError):
            EquipmentCode.from_raw("SP--1")

    def test_compose_zero_pads_to_4(self) -> None:
        code = EquipmentCode.compose("SP", 1)
        assert code.raw == "SP-0001"

    def test_compose_large_seq(self) -> None:
        code = EquipmentCode.compose("SP", 99999)
        assert code.raw == "SP-99999"

    def test_compose_invalid_prefix(self) -> None:
        with pytest.raises(ValueError):
            EquipmentCode.compose("1SP", 1)

    def test_compose_zero_seq(self) -> None:
        with pytest.raises(ValueError):
            EquipmentCode.compose("SP", 0)

    def test_frozen(self) -> None:
        code = EquipmentCode.from_raw("SP-0001")
        with pytest.raises((AttributeError, TypeError)):
            code.prefix = "XX"


class TestSiteCode:
    def test_round_trip(self) -> None:
        code = SiteCode.from_raw("A-1")
        assert code.prefix == "A"
        assert code.seq == 1
        assert code.raw == "A-1"


class TestSystemCode:
    def test_round_trip(self) -> None:
        code = SystemCode.from_raw("SYS-42")
        assert code.prefix == "SYS"
        assert code.seq == 42


# ---------------------------------------------------------------------------
# 编码生成器（IdGen 注入）
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FakeIdGen:
    """可确定性 IdGen 替身。"""
    values: tuple[str, ...]
    index: int = 0

    def new_id(self) -> str:
        if self.index >= len(self.values):
            raise RuntimeError("exhausted")
        value = self.values[self.index]
        object.__setattr__(self, "index", self.index + 1)
        return value


class TestEquipmentCodeGenerator:
    def test_next_code_default_prefix(self) -> None:
        idgen = FakeIdGen(("0001xxxx",))
        gen = EquipmentCodeGenerator(idgen)
        code = gen.next_code()
        assert code.raw == "SP-0002"

    def test_next_code_custom_prefix(self) -> None:
        idgen = FakeIdGen(("42yyyy",))
        gen = EquipmentCodeGenerator(idgen)
        code = gen.next_code(prefix="PU")
        assert code.raw == "PU-0043"

    def test_next_code_no_digits(self) -> None:
        idgen = FakeIdGen(("abcd",))
        gen = EquipmentCodeGenerator(idgen)
        code = gen.next_code()
        assert code.raw == "SP-0001"

    def test_next_code_multiple_calls(self) -> None:
        idgen = FakeIdGen(("0001a", "0002b"))
        gen = EquipmentCodeGenerator(idgen)
        c1 = gen.next_code()
        c2 = gen.next_code()
        assert c1.raw == "SP-0002"
        assert c2.raw == "SP-0003"

    def test_next_code_truncates_long_digit_sequence(self) -> None:
        idgen = FakeIdGen(("123456789",))
        gen = EquipmentCodeGenerator(idgen)
        code = gen.next_code()
        assert code.seq == 1235  # 1234 + 1