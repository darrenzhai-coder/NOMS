"""容量规格与 OSA-CBM 映射单元测试（F-SYS-11）。"""

from __future__ import annotations

from datetime import datetime

import pytest

from nom.application.capacity_service import (
    CapacityProvider,
    CapacityService,
    create_default_capacity_specs,
)
from nom.domain.capacity import (
    CapacitySpec,
    CapacityUsage,
    CapacityValidationResult,
    OsaCbmLayer,
)
from nom.ports.clock import Clock

# ---------------------------------------------------------------------------
# 桩件
# ---------------------------------------------------------------------------


class StubClock(Clock):
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 11, 8, 12, 0, 0)

    def now(self) -> datetime:
        return self._now


class StubCapacityProvider(CapacityProvider):
    def __init__(self, usages: dict[OsaCbmLayer, CapacityUsage] | None = None) -> None:
        self._usages = usages or {}

    def get_current_usage(self, layer: OsaCbmLayer) -> CapacityUsage:
        return self._usages.get(layer, CapacityUsage())


# ---------------------------------------------------------------------------
# 辅助构造器
# ---------------------------------------------------------------------------


def _make_spec(
    layer: OsaCbmLayer = OsaCbmLayer.ASSET,
    max_equipment: int = 500,
    max_sensors: int = 5000,
    max_data_points_per_sec: int = 50000,
    storage_gb: float = 50.0,
    note: str = "",
) -> CapacitySpec:
    return CapacitySpec(
        layer=layer,
        max_equipment=max_equipment,
        max_sensors=max_sensors,
        max_data_points_per_sec=max_data_points_per_sec,
        storage_gb=storage_gb,
        note=note,
    )


def _make_usage(
    current_equipment: int = 0,
    current_sensors: int = 0,
    current_data_points_per_sec: int = 0,
    storage_used_gb: float = 0.0,
) -> CapacityUsage:
    return CapacityUsage(
        current_equipment=current_equipment,
        current_sensors=current_sensors,
        current_data_points_per_sec=current_data_points_per_sec,
        storage_used_gb=storage_used_gb,
    )


def _make_service(
    specs: dict[OsaCbmLayer, CapacitySpec] | None = None,
    provider: CapacityProvider | None = None,
) -> CapacityService:
    return CapacityService(
        specs=specs if specs is not None else create_default_capacity_specs(),
        provider=provider or StubCapacityProvider(),
        clock=StubClock(),
    )


# ---------------------------------------------------------------------------
# OsaCbmLayer 测试
# ---------------------------------------------------------------------------


class TestOsaCbmLayer:
    """OSA-CBM 四层枚举测试。"""

    def test_layer_values(self) -> None:
        """验证层级枚举值。"""
        assert OsaCbmLayer.ASSET.value == "asset"
        assert OsaCbmLayer.COMPONENT.value == "component"
        assert OsaCbmLayer.SUBSYSTEM.value == "subsystem"
        assert OsaCbmLayer.SYSTEM.value == "system"

    def test_display_names(self) -> None:
        """验证中文显示名。"""
        assert OsaCbmLayer.ASSET.display_name == "资产层"
        assert OsaCbmLayer.COMPONENT.display_name == "组件层"
        assert OsaCbmLayer.SUBSYSTEM.display_name == "子系统层"
        assert OsaCbmLayer.SYSTEM.display_name == "系统层"

    def test_order(self) -> None:
        """验证层级序号。"""
        assert OsaCbmLayer.ASSET.order == 0
        assert OsaCbmLayer.COMPONENT.order == 1
        assert OsaCbmLayer.SUBSYSTEM.order == 2
        assert OsaCbmLayer.SYSTEM.order == 3

    def test_parent_layer(self) -> None:
        """验证父层级映射。"""
        assert OsaCbmLayer.COMPONENT.parent_layer == OsaCbmLayer.ASSET
        assert OsaCbmLayer.SUBSYSTEM.parent_layer == OsaCbmLayer.COMPONENT
        assert OsaCbmLayer.SYSTEM.parent_layer == OsaCbmLayer.SUBSYSTEM
        assert OsaCbmLayer.ASSET.parent_layer is None

    def test_child_layers(self) -> None:
        """验证子层级映射。"""
        assert OsaCbmLayer.ASSET.child_layers == (OsaCbmLayer.COMPONENT,)
        assert OsaCbmLayer.SYSTEM.child_layers == ()

    def test_is_above_below(self) -> None:
        """验证层级高低判断。"""
        assert OsaCbmLayer.SYSTEM.is_above(OsaCbmLayer.ASSET)
        assert OsaCbmLayer.ASSET.is_below(OsaCbmLayer.SYSTEM)
        assert not OsaCbmLayer.ASSET.is_above(OsaCbmLayer.SYSTEM)

    def test_from_string(self) -> None:
        """从字符串解析枚举。"""
        assert OsaCbmLayer("asset") == OsaCbmLayer.ASSET
        assert OsaCbmLayer("system") == OsaCbmLayer.SYSTEM

    def test_from_invalid_string_raises(self) -> None:
        """无效字符串抛出 ValueError。"""
        with pytest.raises(ValueError):
            OsaCbmLayer("invalid")


# ---------------------------------------------------------------------------
# CapacitySpec 测试
# ---------------------------------------------------------------------------


class TestCapacitySpec:
    """容量规格 dataclass 测试。"""

    def test_create_spec(self) -> None:
        """创建容量规格。"""
        spec = _make_spec()
        assert spec.layer == OsaCbmLayer.ASSET
        assert spec.max_equipment == 500
        assert spec.max_sensors == 5000
        assert spec.storage_gb == 50.0

    def test_to_dict(self) -> None:
        """序列化为字典。"""
        spec = _make_spec(note="测试备注")
        d = spec.to_dict()
        assert d["layer"] == "asset"
        assert d["layer_display"] == "资产层"
        assert d["max_equipment"] == 500
        assert d["note"] == "测试备注"

    @pytest.mark.parametrize(
        "field_name,value",
        [
            ("max_equipment", 0),
            ("max_equipment", -1),
            ("max_sensors", 0),
            ("max_data_points_per_sec", 0),
            ("storage_gb", 0),
            ("storage_gb", -1.0),
        ],
    )
    def test_invalid_values_raise(self, field_name: str, value: int | float) -> None:
        """无效值抛出 ValueError。"""
        kwargs = {field_name: value}
        with pytest.raises(ValueError):
            _make_spec(**kwargs)


# ---------------------------------------------------------------------------
# CapacityUsage 测试
# ---------------------------------------------------------------------------


class TestCapacityUsage:
    """容量使用情况测试。"""

    def test_create_usage(self) -> None:
        """创建容量使用情况。"""
        usage = _make_usage(
            current_equipment=100,
            current_sensors=1000,
            storage_used_gb=10.5,
        )
        assert usage.current_equipment == 100
        assert usage.current_sensors == 1000
        assert usage.storage_used_gb == 10.5

    @pytest.mark.parametrize(
        "field_name,value",
        [
            ("current_equipment", -1),
            ("current_sensors", -1),
            ("storage_used_gb", -0.1),
        ],
    )
    def test_negative_values_raise(self, field_name: str, value: int | float) -> None:
        """负值抛出 ValueError。"""
        kwargs = {field_name: value}
        with pytest.raises(ValueError):
            _make_usage(**kwargs)


# ---------------------------------------------------------------------------
# CapacityValidationResult 测试
# ---------------------------------------------------------------------------


class TestCapacityValidationResult:
    """容量校验结果测试。"""

    def test_create_result(self) -> None:
        """创建校验结果。"""
        spec = _make_spec()
        usage = _make_usage(current_equipment=250, current_sensors=2500)
        result = CapacityValidationResult(
            spec=spec,
            usage=usage,
            equipment_utilization=0.5,
            sensor_utilization=0.5,
            data_rate_utilization=0.0,
            storage_utilization=0.0,
            is_over_limit=False,
        )
        assert result.max_utilization == 0.5
        assert not result.is_over_limit

    def test_to_dict(self) -> None:
        """序列化为字典。"""
        spec = _make_spec()
        usage = _make_usage()
        result = CapacityValidationResult(
            spec=spec,
            usage=usage,
            equipment_utilization=0.0,
            sensor_utilization=0.0,
            data_rate_utilization=0.0,
            storage_utilization=0.0,
            is_over_limit=False,
            warnings=("测试警告",),
        )
        d = result.to_dict()
        assert "spec" in d
        assert "utilization" in d
        assert "warnings" in d
        assert d["is_over_limit"] is False


# ---------------------------------------------------------------------------
# CapacityService 测试
# ---------------------------------------------------------------------------


class TestCapacityService:
    """容量服务测试。"""

    def test_get_spec(self) -> None:
        """获取指定层级的容量规格。"""
        svc = _make_service()
        spec = svc.get_spec(OsaCbmLayer.ASSET)
        assert spec.layer == OsaCbmLayer.ASSET
        assert spec.max_equipment == 500

    def test_get_spec_invalid_layer_raises(self) -> None:
        """获取不存在的层级抛出 KeyError。"""
        svc = _make_service(specs={})
        with pytest.raises(KeyError):
            svc.get_spec(OsaCbmLayer.ASSET)

    def test_get_all_specs(self) -> None:
        """获取所有层级的容量规格。"""
        svc = _make_service()
        specs = svc.get_all_specs()
        assert len(specs) == 4
        # 验证按层级升序
        assert specs[0].layer == OsaCbmLayer.ASSET
        assert specs[1].layer == OsaCbmLayer.COMPONENT
        assert specs[2].layer == OsaCbmLayer.SUBSYSTEM
        assert specs[3].layer == OsaCbmLayer.SYSTEM

    def test_validate_usage_normal(self) -> None:
        """正常使用校验。"""
        svc = _make_service()
        spec = svc.get_spec(OsaCbmLayer.ASSET)
        usage = _make_usage(
            current_equipment=250,
            current_sensors=2500,
            storage_used_gb=25.0,
        )
        result = svc.validate_usage(spec, usage)
        assert not result.is_over_limit
        assert result.equipment_utilization == 0.5
        assert result.sensor_utilization == 0.5
        assert result.storage_utilization == 0.5

    def test_validate_usage_over_limit(self) -> None:
        """超限使用校验。"""
        svc = _make_service()
        spec = svc.get_spec(OsaCbmLayer.ASSET)
        usage = _make_usage(
            current_equipment=600,  # 超限
            current_sensors=2500,
            storage_used_gb=60.0,  # 超限
        )
        result = svc.validate_usage(spec, usage)
        assert result.is_over_limit
        assert len(result.errors) > 0
        assert any("超出容量上限" in e for e in result.errors)

    def test_validate_usage_warning(self) -> None:
        """接近阈值预警。"""
        svc = _make_service()
        spec = svc.get_spec(OsaCbmLayer.ASSET)
        usage = _make_usage(
            current_equipment=420,  # 84%
            current_sensors=2500,
            storage_used_gb=25.0,
        )
        result = svc.validate_usage(spec, usage)
        assert not result.is_over_limit
        assert len(result.warnings) > 0
        assert any("接近容量上限" in w for w in result.warnings)

    def test_validate_usage_with_provider(self) -> None:
        """使用 provider 获取使用情况。"""
        provider = StubCapacityProvider(
            {
                OsaCbmLayer.ASSET: _make_usage(
                    current_equipment=100,
                    current_sensors=1000,
                ),
            }
        )
        svc = _make_service(provider=provider)
        spec = svc.get_spec(OsaCbmLayer.ASSET)
        result = svc.validate_usage(spec)  # 不传入 usage，从 provider 获取
        assert result.usage.current_equipment == 100
        assert result.usage.current_sensors == 1000

    def test_generate_mapping_doc(self) -> None:
        """生成 OSA-CBM 映射文档。"""
        svc = _make_service()
        doc = svc.generate_mapping_doc()
        assert doc["standard"] == "GB/T 46129—2025"
        assert doc["clause"] == "7.4.1.1"
        assert doc["feature_id"] == "F-SYS-11"
        assert doc["total_layers"] == 4
        assert len(doc["layers"]) == 4

        # 验证层级结构
        layer_values = [item["layer"] for item in doc["layers"]]
        assert layer_values == ["asset", "component", "subsystem", "system"]

        # 验证父层级关系
        for layer_data in doc["layers"]:
            if layer_data["layer"] == "component":
                assert layer_data["parent_layer"] == "asset"


# ---------------------------------------------------------------------------
# create_default_capacity_specs 测试
# ---------------------------------------------------------------------------


class TestCreateDefaultCapacitySpecs:
    """默认容量规格创建测试。"""

    def test_create_all_specs(self) -> None:
        """创建所有层级的默认规格。"""
        specs = create_default_capacity_specs()
        assert len(specs) == 4
        assert OsaCbmLayer.ASSET in specs
        assert OsaCbmLayer.SYSTEM in specs

    def test_asset_spec_values(self) -> None:
        """资产层规格值。"""
        specs = create_default_capacity_specs()
        asset_spec = specs[OsaCbmLayer.ASSET]
        assert asset_spec.max_equipment == 500
        assert asset_spec.max_sensors == 5000
        assert asset_spec.storage_gb == 50.0

    def test_system_spec_values(self) -> None:
        """系统层规格值。"""
        specs = create_default_capacity_specs()
        system_spec = specs[OsaCbmLayer.SYSTEM]
        assert system_spec.max_equipment == 20
        assert system_spec.max_sensors == 500
        assert system_spec.storage_gb == 5.0
