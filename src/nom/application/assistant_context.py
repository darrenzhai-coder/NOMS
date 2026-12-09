"""运维上下文聚合（F-KB-02、ADR-0021 §4）。

只输出脱敏白名单字段，供 LLM 表述层与侧边栏展示：
- 允许：设备编码、设备类型/系统、健康分与等级、三态状态、预警级别与标题、
  传感器**相对限值的偏离比例**与状态；
- 禁止：原始时序点、设备中文全称、人员信息、审计日志、备份/配置内容。

当前业务数据来自 ``demo_data``（``dataSource=simulated``），上下文显式标注，
避免把仿真值当作真实运行数据。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from nom.application.demo_data import (
    DEMO_DEVICES,
    DEMO_HEALTH_DISTRIBUTION,
    DEMO_OVERVIEW,
    DEMO_TREND,
    DEMO_WARNINGS,
)
from nom.ports.clock import Clock

__all__ = [
    "DeviceContext",
    "OperationsContext",
    "SensorContext",
    "TrendPoint",
    "WarningContext",
    "build_operations_context",
]

_MAX_DEVICES = 20
_MAX_WARNINGS = 20


@dataclass(frozen=True, slots=True)
class SensorContext:
    """单个测点的偏离摘要（不含原始值）。"""

    name: str
    state: str
    ratio_to_limit: float


@dataclass(frozen=True, slots=True)
class DeviceContext:
    """设备摘要。"""

    code: str
    equipment_type: str
    system: str
    health_score: int
    health_level: str
    status: str
    open_warnings: int
    sensors: tuple[SensorContext, ...]


@dataclass(frozen=True, slots=True)
class WarningContext:
    """预警摘要。"""

    warning_id: str
    level: str
    title: str
    equipment_code: str
    status: str
    rule_version: str


@dataclass(frozen=True, slots=True)
class TrendPoint:
    """健康趋势点。"""

    date: str
    avg_health: float
    anomaly_count: int


@dataclass(frozen=True, slots=True)
class OperationsContext:
    """一次快照的运维上下文。"""

    generated_at: datetime
    data_source: str
    total_equipment: int
    running_equipment: int
    avg_health: float
    open_warnings: int
    health_distribution: tuple[tuple[str, int], ...]
    devices: tuple[DeviceContext, ...]
    warnings: tuple[WarningContext, ...]
    trend: tuple[TrendPoint, ...]

    def to_payload(self) -> dict[str, object]:
        """序列化为发送给 LLM 的白名单结构。"""
        return {
            "generatedAt": self.generated_at.isoformat(),
            "dataSource": self.data_source,
            "overview": {
                "totalEquipment": self.total_equipment,
                "runningEquipment": self.running_equipment,
                "avgHealth": self.avg_health,
                "openWarnings": self.open_warnings,
                "healthDistribution": dict(self.health_distribution),
            },
            "devices": [
                {
                    "code": d.code,
                    "type": d.equipment_type,
                    "system": d.system,
                    "healthScore": d.health_score,
                    "healthLevel": d.health_level,
                    "status": d.status,
                    "openWarnings": d.open_warnings,
                    "sensors": [
                        {
                            "name": s.name,
                            "state": s.state,
                            "ratioToLimit": s.ratio_to_limit,
                        }
                        for s in d.sensors
                    ],
                }
                for d in self.devices
            ],
            "warnings": [
                {
                    "id": w.warning_id,
                    "level": w.level,
                    "title": w.title,
                    "equipmentCode": w.equipment_code,
                    "status": w.status,
                    "ruleVersion": w.rule_version,
                }
                for w in self.warnings
            ],
            "trend": [
                {"date": t.date, "avgHealth": t.avg_health, "anomalyCount": t.anomaly_count}
                for t in self.trend
            ],
        }

    def digest_text(self) -> str:
        """生成用于本地模板降级的中文摘要（确定性、不编造）。"""
        risk = sorted(self.devices, key=lambda d: d.health_score)[:3]
        risk_text = "、".join(
            f"{d.code}（健康分 {d.health_score}，{d.health_level}）" for d in risk
        )
        return (
            f"数据源：{self.data_source}；设备 {self.total_equipment} 台，"
            f"平均健康分 {self.avg_health}，未关闭预警 {self.open_warnings} 条。"
            f"健康分最低：{risk_text or '无数据'}。"
        )


def build_operations_context(
    *,
    clock: Clock,
    max_devices: int = _MAX_DEVICES,
    max_warnings: int = _MAX_WARNINGS,
) -> OperationsContext:
    """采集当前可用的只读运维上下文。"""
    devices: list[DeviceContext] = []
    code_by_id = {str(d.get("id")): str(d.get("id")) for d in DEMO_DEVICES}
    for raw in DEMO_DEVICES[:max_devices]:
        sensors: list[SensorContext] = []
        for sensor in raw.get("sensors", []):
            limit = float(sensor.get("limit") or 0.0)
            value = float(sensor.get("value") or 0.0)
            ratio = round(value / limit, 3) if limit > 0 else 0.0
            sensors.append(
                SensorContext(
                    name=str(sensor.get("name", "")),
                    state=str(sensor.get("status", "")),
                    ratio_to_limit=ratio,
                )
            )
        devices.append(
            DeviceContext(
                code=str(raw.get("id", "")),
                equipment_type=str(raw.get("category", "")),
                system=str(raw.get("system", "")),
                health_score=int(raw.get("healthScore", 0)),
                health_level=str(raw.get("healthLabel", "")),
                status=str(raw.get("status", "")),
                open_warnings=int(raw.get("warningCount", 0)),
                sensors=tuple(sensors),
            )
        )

    warnings: list[WarningContext] = []
    for raw in DEMO_WARNINGS[:max_warnings]:
        eq_id = str(raw.get("equipmentId", ""))
        warnings.append(
            WarningContext(
                warning_id=str(raw.get("id", "")),
                level=str(raw.get("level", "")),
                title=str(raw.get("title", "")),
                equipment_code=code_by_id.get(eq_id, eq_id),
                status=str(raw.get("status", "")),
                rule_version=str(raw.get("ruleVersion", "")),
            )
        )

    trend = tuple(
        TrendPoint(
            date=str(item.get("date", "")),
            avg_health=float(item.get("avgHealth", 0.0)),
            anomaly_count=int(item.get("anomalyCount", 0)),
        )
        for item in DEMO_TREND
    )

    open_warnings = sum(
        1 for raw in DEMO_WARNINGS if str(raw.get("status", "")) not in {"已解决", "已关闭"}
    )
    return OperationsContext(
        generated_at=clock.now_utc(),
        data_source=str(DEMO_DEVICES[0].get("dataSource", "simulated"))
        if DEMO_DEVICES
        else "unknown",
        total_equipment=int(DEMO_OVERVIEW.get("totalEquipment", len(devices))),
        running_equipment=int(DEMO_OVERVIEW.get("runningEquipment", len(devices))),
        avg_health=float(DEMO_OVERVIEW.get("avgHealth", 0.0)),
        open_warnings=open_warnings,
        health_distribution=tuple((str(k), int(v)) for k, v in DEMO_HEALTH_DISTRIBUTION.items()),
        devices=tuple(devices),
        warnings=tuple(warnings),
        trend=trend,
    )
