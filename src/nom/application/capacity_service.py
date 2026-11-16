"""容量规格应用服务（F-SYS-11、GB/T 46129 7.4.1.1）。

提供容量规格查询、使用校验与 OSA-CBM 映射文档生成。
所有外部依赖经端口注入，不直接访问数据库/文件系统。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from nom.domain.capacity import (
    CapacitySpec,
    CapacityUsage,
    CapacityValidationResult,
    OsaCbmLayer,
)
from nom.ports.clock import Clock

__all__ = ["CapacityService", "CapacityProvider"]


@runtime_checkable
class CapacityProvider(Protocol):
    """容量数据源端口（解耦具体实现）。"""

    def get_current_usage(self, layer: OsaCbmLayer) -> CapacityUsage: ...


@dataclass(frozen=True, slots=True)
class CapacityService:
    """容量规格应用服务。"""

    specs: dict[OsaCbmLayer, CapacitySpec]
    provider: CapacityProvider
    clock: Clock
    warning_threshold: float = 0.8  # 80% 预警阈值

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------
    def get_spec(self, layer: OsaCbmLayer) -> CapacitySpec:
        """获取指定层级的容量规格。

        Args:
            layer: OSA-CBM 层级

        Returns:
            该层级的容量规格

        Raises:
            KeyError: 未找到该层级的规格
        """
        if layer not in self.specs:
            raise KeyError(f"未找到层级 {layer.value} 的容量规格")
        return self.specs[layer]

    def get_all_specs(self) -> list[CapacitySpec]:
        """获取所有层级的容量规格（按层级升序）。"""
        return sorted(self.specs.values(), key=lambda s: s.layer.order)

    def validate_usage(
        self,
        spec: CapacitySpec,
        usage: CapacityUsage | None = None,
    ) -> CapacityValidationResult:
        """校验当前使用是否超出容量规格。

        Args:
            spec: 容量规格
            usage: 当前使用情况（可选，默认从 provider 获取）

        Returns:
            校验结果，含利用率与告警/错误信息
        """
        if usage is None:
            usage = self.provider.get_current_usage(spec.layer)

        # 计算各维度利用率
        equip_util = self._safe_divide(usage.current_equipment, spec.max_equipment)
        sensor_util = self._safe_divide(usage.current_sensors, spec.max_sensors)
        data_util = self._safe_divide(
            usage.current_data_points_per_sec, spec.max_data_points_per_sec
        )
        storage_util = self._safe_divide(usage.storage_used_gb, spec.storage_gb)

        # 判断是否超限
        is_over_limit = any(u > 1.0 for u in (equip_util, sensor_util, data_util, storage_util))

        # 生成告警（超过阈值但 < 100%）
        warnings: list[str] = []
        errors: list[str] = []

        self._add_utilization_message("设备", equip_util, warnings, errors, spec.layer.display_name)
        self._add_utilization_message(
            "测点", sensor_util, warnings, errors, spec.layer.display_name
        )
        self._add_utilization_message(
            "数据速率", data_util, warnings, errors, spec.layer.display_name
        )
        self._add_utilization_message(
            "存储", storage_util, warnings, errors, spec.layer.display_name
        )

        return CapacityValidationResult(
            spec=spec,
            usage=usage,
            equipment_utilization=equip_util,
            sensor_utilization=sensor_util,
            data_rate_utilization=data_util,
            storage_utilization=storage_util,
            is_over_limit=is_over_limit,
            warnings=tuple(warnings),
            errors=tuple(errors),
        )

    def generate_mapping_doc(self) -> dict[str, object]:
        """生成 OSA-CBM 四层映射文档。

        返回结构化数据，供前端展示或导出。
        """
        layers = self.get_all_specs()
        now = self.clock.now()

        mapping = []
        for spec in layers:
            parent = spec.layer.parent_layer
            parent_spec = self.specs.get(parent) if parent else None
            mapping.append(
                {
                    "layer": spec.layer.value,
                    "layer_display": spec.layer.display_name,
                    "layer_order": spec.layer.order,
                    "parent_layer": parent.value if parent else None,
                    "parent_layer_display": parent.display_name if parent else None,
                    "parent_max_equipment": parent_spec.max_equipment if parent_spec else None,
                    "capacity": spec.to_dict(),
                }
            )

        return {
            "generated_at": now.isoformat(),
            "standard": "GB/T 46129—2025",
            "clause": "7.4.1.1",
            "feature_id": "F-SYS-11",
            "layers": mapping,
            "total_layers": len(layers),
        }

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------
    @staticmethod
    def _safe_divide(numerator: float, denominator: float) -> float:
        """安全除法，分母为 0 时返回 0.0。"""
        if denominator == 0:
            return 0.0
        return numerator / denominator

    def _add_utilization_message(
        self,
        name: str,
        utilization: float,
        warnings: list[str],
        errors: list[str],
        layer_name: str,
    ) -> None:
        """根据利用率添加告警或错误信息。"""
        if utilization > 1.0:
            errors.append(f"{layer_name} {name} 已超出容量上限（{utilization:.1%}）")
        elif utilization > self.warning_threshold:
            warnings.append(f"{layer_name} {name} 接近容量上限（{utilization:.1%}）")


def create_default_capacity_specs() -> dict[OsaCbmLayer, CapacitySpec]:
    """创建默认容量规格（基于 F-SYS-13 性能基准实测）。

    这些值来自 M36-14 性能基准实测，应在配置文件中覆盖。
    """
    return {
        OsaCbmLayer.ASSET: CapacitySpec(
            layer=OsaCbmLayer.ASSET,
            max_equipment=500,
            max_sensors=5000,
            max_data_points_per_sec=50000,
            storage_gb=50.0,
            note="单资产层：单台设备/测点",
        ),
        OsaCbmLayer.COMPONENT: CapacitySpec(
            layer=OsaCbmLayer.COMPONENT,
            max_equipment=100,
            max_sensors=2000,
            max_data_points_per_sec=20000,
            storage_gb=20.0,
            note="组件层：设备子系统",
        ),
        OsaCbmLayer.SUBSYSTEM: CapacitySpec(
            layer=OsaCbmLayer.SUBSYSTEM,
            max_equipment=50,
            max_sensors=1000,
            max_data_points_per_sec=10000,
            storage_gb=10.0,
            note="子系统层：跨系统关联",
        ),
        OsaCbmLayer.SYSTEM: CapacitySpec(
            layer=OsaCbmLayer.SYSTEM,
            max_equipment=20,
            max_sensors=500,
            max_data_points_per_sec=5000,
            storage_gb=5.0,
            note="系统层：工艺系统",
        ),
    }
