"""领域实体（Equipment / Site / System / Component / Sensor）的单元测试。

覆盖：构造、序列化、软删除、版本自增、Sensor 校验。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone

import pytest

from nom.domain.codes import (
    EquipmentCode,
    EquipmentStatus,
    SensorStatus,
    SiteCode,
    SystemCode,
    SystemKind,
)
from nom.domain.entities import Component, Equipment, Sensor, Site, System
from nom.ports.clock import Clock

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FixedClock(Clock):
    """确定性时钟。"""
    value: datetime

    def now_utc(self) -> datetime:
        return self.value


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)
_SITE_CODE = SiteCode.from_raw("A-1")
_SYSTEM_CODE = SystemCode.from_raw("SYS-0001")
_EQUIPMENT_CODE = EquipmentCode.from_raw("SP-0001")


# ---------------------------------------------------------------------------
# Site / System / Component
# ---------------------------------------------------------------------------

class TestSite:
    def test_construction(self) -> None:
        site = Site(id="s1", code=_SITE_CODE, name="一号厂区", created_at=_NOW)
        assert site.id == "s1"
        assert site.name == "一号厂区"
        assert site.created_at.tzinfo is not None

    def test_frozen(self) -> None:
        site = Site(id="s1", code=_SITE_CODE, name="一号厂区", created_at=_NOW)
        with pytest.raises((AttributeError, TypeError)):
            site.name = "二号"


class TestSystem:
    def test_construction(self) -> None:
        system = System(
            id="sys1",
            site_id="s1",
            code=_SYSTEM_CODE,
            name="主泵系统",
            kind=SystemKind.PUMP,
        )
        assert system.kind == SystemKind.PUMP


class TestComponent:
    def test_construction(self) -> None:
        comp = Component(id="c1", equipment_id="e1", name="泵壳", kind="casting")
        assert comp.equipment_id == "e1"


# ---------------------------------------------------------------------------
# Equipment：软删除 + 乐观锁
# ---------------------------------------------------------------------------

class TestEquipment:
    def _make(self, **overrides):
        defaults = {
            "id": "e1",
            "system_id": "sys1",
            "code": _EQUIPMENT_CODE,
            "name": "主冷却泵",
            "model": None,
            "category": "pump",
            "rated_power": 1500.0,
            "design_life_hours": 200000,
            "status": EquipmentStatus.ONLINE,
            "commissioned_at": _NOW,
            "version": 1,
            "deleted_at": None,
        }
        defaults.update(overrides)
        return Equipment(**defaults)

    def test_construction(self) -> None:
        eq = self._make()
        assert eq.code.raw == "SP-0001"
        assert eq.version == 1
        assert eq.deleted_at is None

    def test_is_soft_deleted_initial(self) -> None:
        eq = self._make()
        assert not eq.is_soft_deleted()

    def test_soft_delete_sets_deleted_at_and_status(self) -> None:
        eq = self._make()
        clock = FixedClock(_NOW)
        deleted = eq.soft_delete(clock)
        assert deleted.deleted_at == _NOW
        assert deleted.status == EquipmentStatus.DECOMMISSIONED
        assert deleted.is_soft_deleted()
        # 原实例不可变
        assert eq.deleted_at is None

    def test_soft_delete_returns_new_instance(self) -> None:
        eq = self._make()
        clock = FixedClock(_NOW)
        deleted = eq.soft_delete(clock)
        assert deleted is not eq
        assert deleted.version == eq.version  # 软删除不改变版本号

    def test_bump_version(self) -> None:
        eq = self._make()
        v2 = eq.bump_version()
        assert v2.version == 2
        assert eq.version == 1

    def test_bump_version_is_chainable(self) -> None:
        eq = self._make()
        v3 = eq.bump_version().bump_version()
        assert v3.version == 3

    def test_frozen(self) -> None:
        eq = self._make()
        with pytest.raises((AttributeError, TypeError)):
            eq.version = 99

    def test_optional_fields_default(self) -> None:
        eq = self._make(model=None, rated_power=None, design_life_hours=None)
        assert eq.model is None
        assert eq.rated_power is None

    def test_replace_with_new_values(self) -> None:
        eq = self._make()
        updated = replace(eq, name="新名称", version=2)
        assert updated.name == "新名称"
        assert updated.version == 2


# ---------------------------------------------------------------------------
# Sensor：校验
# ---------------------------------------------------------------------------

class TestSensor:
    def test_construction(self) -> None:
        s = Sensor(
            id="s1",
            equipment_id="e1",
            metric="temperature",
            unit="℃",
            range_min=0.0,
            range_max=100.0,
            sampling_interval_seconds=60,
        )
        assert s.status == SensorStatus.ACTIVE

    def test_with_component_id(self) -> None:
        s = Sensor(
            id="s2",
            equipment_id="e1",
            component_id="c1",
            metric="vibration",
            unit="mm/s",
            range_min=0.0,
            range_max=50.0,
        )
        assert s.component_id == "c1"

    def test_range_min_ge_range_max_raises(self) -> None:
        with pytest.raises(ValueError, match=r"range_min"):
            Sensor(
                id="s3",
                equipment_id="e1",
                metric="x",
                unit="y",
                range_min=100.0,
                range_max=100.0,
            )

    def test_range_min_gt_range_max_raises(self) -> None:
        with pytest.raises(ValueError, match=r"range_min"):
            Sensor(
                id="s4",
                equipment_id="e1",
                metric="x",
                unit="y",
                range_min=150.0,
                range_max=100.0,
            )

    def test_zero_sampling_interval_raises(self) -> None:
        with pytest.raises(ValueError, match=r"sampling_interval"):
            Sensor(
                id="s5",
                equipment_id="e1",
                metric="x",
                unit="y",
                range_min=0.0,
                range_max=100.0,
                sampling_interval_seconds=0,
            )

    def test_negative_sampling_interval_raises(self) -> None:
        with pytest.raises(ValueError, match=r"sampling_interval"):
            Sensor(
                id="s6",
                equipment_id="e1",
                metric="x",
                unit="y",
                range_min=0.0,
                range_max=100.0,
                sampling_interval_seconds=-10,
            )

    def test_empty_metric_raises(self) -> None:
        with pytest.raises(ValueError, match=r"metric"):
            Sensor(
                id="s7",
                equipment_id="e1",
                metric="",
                unit="y",
                range_min=0.0,
                range_max=100.0,
            )

    def test_whitespace_metric_raises(self) -> None:
        with pytest.raises(ValueError, match=r"metric"):
            Sensor(
                id="s8",
                equipment_id="e1",
                metric="   ",
                unit="y",
                range_min=0.0,
                range_max=100.0,
            )

    def test_empty_unit_raises(self) -> None:
        with pytest.raises(ValueError, match=r"unit"):
            Sensor(
                id="s9",
                equipment_id="e1",
                metric="x",
                unit="",
                range_min=0.0,
                range_max=100.0,
            )