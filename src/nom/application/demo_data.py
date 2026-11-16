"""核电运维演示仿真数据。

数据来源：基于以下公开技术文档的典型参数范围构造的仿真数据：
  - IAEA PRIS（国际原子能机构动力堆信息系统）公开报告
  - NRC RIS（美国核管会设备可靠性数据库）
  - EPRI 核电设备老化管理指南
  - 中国核能行业协会核电设备可靠性统计

声明：非真实运行数据，仅用于系统功能演示与测试验证。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

__all__ = [
    "DEMO_DEVICES",
    "DEMO_HEALTH_DISTRIBUTION",
    "DEMO_TREND",
    "DEMO_EQUIPMENT_HEALTH_TREND",
    "DEMO_WARNINGS",
    "DEMO_WARNING_STATS",
    "DEMO_OVERVIEW",
    "DEMO_EQUIPMENT_DETAIL",
    "DEMO_DIAGNOSIS_DETAIL",
    "DEMO_REPORTS",
]

# 基准时间
_BASE = datetime(2026, 11, 6, 14, 30, 0, tzinfo=UTC)


def _ts(days_ago: float) -> str:
    """生成 ISO8601 时间戳。"""
    return (_BASE - timedelta(days=days_ago)).isoformat()


# ----------------------------------------------------------------------
# 设备台账（8 台典型压水堆核岛+常规岛设备）
# ----------------------------------------------------------------------

DEMO_DEVICES: list[dict] = [
    {
        "id": "RCP-001",
        "code": "RCP-A",
        "name": "反应堆冷却剂泵 A",
        "category": "核岛主设备",
        "system": "一回路冷却剂系统",
        "location": "反应堆厂房 R-001",
        "healthScore": 72,
        "healthLabel": "DEGRADED",
        "status": "运行中",
        "warningCount": 2,
        "lastActiveAt": _ts(0.02),
        "dataSource": "simulated",
        "sensors": [
            {"name": "驱动轴振动", "value": 4.8, "unit": "mm/s", "limit": 7.1, "status": "正常"},
            {"name": "泵轴承温度", "value": 68.5, "unit": "℃", "limit": 80.0, "status": "正常"},
            {"name": "电机绕组温度", "value": 92.3, "unit": "℃", "limit": 120.0, "status": "正常"},
            {"name": "转速", "value": 1488, "unit": "rpm", "limit": 1500, "status": "正常"},
            {"name": "密封泄漏量", "value": 0.32, "unit": "L/min", "limit": 0.5, "status": "关注"},
        ],
    },
    {
        "id": "RCP-002",
        "code": "RCP-B",
        "name": "反应堆冷却剂泵 B",
        "category": "核岛主设备",
        "system": "一回路冷却剂系统",
        "location": "反应堆厂房 R-002",
        "healthScore": 88,
        "healthLabel": "HEALTHY",
        "status": "运行中",
        "warningCount": 0,
        "lastActiveAt": _ts(0.01),
        "dataSource": "simulated",
        "sensors": [
            {"name": "驱动轴振动", "value": 2.1, "unit": "mm/s", "limit": 7.1, "status": "正常"},
            {"name": "泵轴承温度", "value": 55.2, "unit": "℃", "limit": 80.0, "status": "正常"},
            {"name": "电机绕组温度", "value": 78.6, "unit": "℃", "limit": 120.0, "status": "正常"},
            {"name": "转速", "value": 1492, "unit": "rpm", "limit": 1500, "status": "正常"},
            {"name": "密封泄漏量", "value": 0.08, "unit": "L/min", "limit": 0.5, "status": "正常"},
        ],
    },
    {
        "id": "SG-001",
        "code": "SG-A",
        "name": "蒸汽发生器 A",
        "category": "核岛主设备",
        "system": "二回路给水/蒸汽系统",
        "location": "反应堆厂房 SG-001",
        "healthScore": 58,
        "healthLabel": "AT_RISK",
        "status": "运行中",
        "warningCount": 3,
        "lastActiveAt": _ts(0.05),
        "dataSource": "simulated",
        "sensors": [
            {"name": "管束压差", "value": 1.85, "unit": "MPa", "limit": 2.0, "status": "关注"},
            {"name": "二次侧压力", "value": 6.72, "unit": "MPa", "limit": 7.0, "status": "正常"},
            {"name": "给水流量", "value": 940, "unit": "t/h", "limit": 1100, "status": "正常"},
            {"name": "蒸汽湿度", "value": 0.25, "unit": "%", "limit": 0.3, "status": "正常"},
            {"name": "传热管壁温", "value": 312.5, "unit": "℃", "limit": 350.0, "status": "正常"},
        ],
    },
    {
        "id": "SG-002",
        "code": "SG-B",
        "name": "蒸汽发生器 B",
        "category": "核岛主设备",
        "system": "二回路给水/蒸汽系统",
        "location": "反应堆厂房 SG-002",
        "healthScore": 91,
        "healthLabel": "HEALTHY",
        "status": "运行中",
        "warningCount": 0,
        "lastActiveAt": _ts(0.01),
        "dataSource": "simulated",
        "sensors": [
            {"name": "管束压差", "value": 1.42, "unit": "MPa", "limit": 2.0, "status": "正常"},
            {"name": "二次侧压力", "value": 6.89, "unit": "MPa", "limit": 7.0, "status": "正常"},
            {"name": "给水流量", "value": 1020, "unit": "t/h", "limit": 1100, "status": "正常"},
            {"name": "蒸汽湿度", "value": 0.12, "unit": "%", "limit": 0.3, "status": "正常"},
            {"name": "传热管壁温", "value": 305.2, "unit": "℃", "limit": 350.0, "status": "正常"},
        ],
    },
    {
        "id": "PRZ-001",
        "code": "PRZ",
        "name": "稳压器",
        "category": "核岛主设备",
        "system": "一回路压力控制系统",
        "location": "反应堆厂房 PRZ",
        "healthScore": 95,
        "healthLabel": "HEALTHY",
        "status": "运行中",
        "warningCount": 0,
        "lastActiveAt": _ts(0.005),
        "dataSource": "simulated",
        "sensors": [
            {"name": "一回路压力", "value": 15.52, "unit": "MPa", "limit": 17.2, "status": "正常"},
            {"name": "液位", "value": 8.4, "unit": "m", "limit": 10.0, "status": "正常"},
            {"name": "饱和温度", "value": 345.0, "unit": "℃", "limit": 360.0, "status": "正常"},
            {"name": "电加热器功率", "value": 280, "unit": "kW", "limit": 1500, "status": "正常"},
        ],
    },
    {
        "id": "TURB-001",
        "code": "TURB",
        "name": "汽轮机",
        "category": "常规岛主设备",
        "system": "能量转换系统",
        "location": "汽轮机厂房 T-001",
        "healthScore": 76,
        "healthLabel": "DEGRADED",
        "status": "运行中",
        "warningCount": 1,
        "lastActiveAt": _ts(0.03),
        "dataSource": "simulated",
        "sensors": [
            {"name": "1号轴承振动", "value": 5.2, "unit": "mm/s", "limit": 7.5, "status": "正常"},
            {"name": "2号轴承振动", "value": 6.8, "unit": "mm/s", "limit": 7.5, "status": "关注"},
            {"name": "推力轴承温度", "value": 82.3, "unit": "℃", "limit": 95.0, "status": "正常"},
            {"name": "转速", "value": 3000, "unit": "rpm", "limit": 3000, "status": "正常"},
            {"name": "主蒸汽流量", "value": 1850, "unit": "t/h", "limit": 2000, "status": "正常"},
        ],
    },
    {
        "id": "COND-001",
        "code": "COND",
        "name": "凝汽器",
        "category": "常规岛主设备",
        "system": "二回路冷凝系统",
        "location": "汽轮机厂房 C-001",
        "healthScore": 85,
        "healthLabel": "HEALTHY",
        "status": "运行中",
        "warningCount": 0,
        "lastActiveAt": _ts(0.02),
        "dataSource": "simulated",
        "sensors": [
            {"name": "真空度", "value": -94.5, "unit": "kPa", "limit": -96.0, "status": "正常"},
            {
                "name": "冷却水进出口温差",
                "value": 9.8,
                "unit": "℃",
                "limit": 12.0,
                "status": "正常",
            },
            {"name": "凝结水含氧量", "value": 12, "unit": "μg/L", "limit": 30, "status": "正常"},
            {"name": "热井水位", "value": 1.2, "unit": "m", "limit": 1.5, "status": "正常"},
        ],
    },
    {
        "id": "FWP-001",
        "code": "FWP-A",
        "name": "给水泵 A",
        "category": "常规岛辅助设备",
        "system": "二回路给水系统",
        "location": "给水泵房 FWP-001",
        "healthScore": 82,
        "healthLabel": "HEALTHY",
        "status": "运行中",
        "warningCount": 0,
        "lastActiveAt": _ts(0.015),
        "dataSource": "simulated",
        "sensors": [
            {"name": "驱动轴振动", "value": 3.5, "unit": "mm/s", "limit": 7.1, "status": "正常"},
            {"name": "泵轴承温度", "value": 62.1, "unit": "℃", "limit": 80.0, "status": "正常"},
            {"name": "给水压力", "value": 8.2, "unit": "MPa", "limit": 9.0, "status": "正常"},
            {"name": "流量", "value": 980, "unit": "t/h", "limit": 1100, "status": "正常"},
        ],
    },
]


# ----------------------------------------------------------------------
# 健康分布
# ----------------------------------------------------------------------

DEMO_HEALTH_DISTRIBUTION: dict[str, int] = {
    "HEALTHY": 5,
    "DEGRADED": 2,
    "AT_RISK": 1,
    "CRITICAL": 0,
    "FAILED": 0,
}


# ----------------------------------------------------------------------
# 健康趋势（最近 7 天）
# ----------------------------------------------------------------------

DEMO_TREND: list[dict] = [
    {"date": "2026-10-31", "avgHealth": 83.5, "anomalyCount": 0},
    {"date": "2026-11-01", "avgHealth": 82.1, "anomalyCount": 1},
    {"date": "2026-11-02", "avgHealth": 80.8, "anomalyCount": 0},
    {"date": "2026-11-03", "avgHealth": 79.5, "anomalyCount": 2},
    {"date": "2026-11-04", "avgHealth": 80.2, "anomalyCount": 1},
    {"date": "2026-11-05", "avgHealth": 80.9, "anomalyCount": 0},
    {"date": "2026-11-06", "avgHealth": 80.9, "anomalyCount": 1},
]


# ----------------------------------------------------------------------
# 预警/告警记录
# ----------------------------------------------------------------------

DEMO_WARNINGS: list[dict] = [
    {
        "id": "WRN-2026-001",
        "equipmentId": "SG-001",
        "equipmentName": "蒸汽发生器 A",
        "level": "major",
        "title": "传热管束压差持续升高",
        "description": "SG-001 管束压差近 7 天从 1.62MPa 升至 1.85MPa，逼近限值 2.0MPa。"
        "疑似管束结垢或微小泄漏，建议在下次停堆换料期间进行涡流检测（ECT）。",
        "raisedAt": _ts(2.5),
        "status": "待处理",
        "ruleVersion": "rules/v1.2",
        "dataSource": "simulated",
    },
    {
        "id": "WRN-2026-002",
        "equipmentId": "RCP-001",
        "equipmentName": "反应堆冷却剂泵 A",
        "level": "minor",
        "title": "驱动轴振动幅值偏高",
        "description": "RCP-001 驱动轴振动 4.8mm/s，高于基线 2.5mm/s 但低于报警限 7.1mm/s。"
        "趋势上升中，建议加强监测频次并关注轴承状态。",
        "raisedAt": _ts(1.8),
        "status": "待处理",
        "ruleVersion": "rules/v1.2",
        "dataSource": "simulated",
    },
    {
        "id": "WRN-2026-003",
        "equipmentId": "TURB-001",
        "equipmentName": "汽轮机",
        "level": "minor",
        "title": "2号轴承振动趋势上升",
        "description": "汽轮机 2 号轴承振动从 5.2mm/s 升至 6.8mm/s，接近报警限 7.5mm/s。"
        "可能与轴系对中偏差或轴承磨损有关，建议振动频谱分析。",
        "raisedAt": _ts(1.2),
        "status": "处理中",
        "ruleVersion": "rules/v1.2",
        "dataSource": "simulated",
    },
    {
        "id": "WRN-2026-004",
        "equipmentId": "SG-001",
        "equipmentName": "蒸汽发生器 A",
        "level": "major",
        "title": "密封泄漏量超关注阈值",
        "description": "SG-001 法兰密封泄漏量 0.32L/min，超过关注阈值 0.3L/min。"
        "建议检查法兰螺栓预紧力与密封件状态。",
        "raisedAt": _ts(0.8),
        "status": "待处理",
        "ruleVersion": "rules/v1.2",
        "dataSource": "simulated",
    },
    {
        "id": "WRN-2026-005",
        "equipmentId": "RCP-001",
        "equipmentName": "反应堆冷却剂泵 A",
        "level": "info",
        "title": "密封泄漏量进入关注区间",
        "description": "RCP-001 密封泄漏量 0.32L/min，进入关注区间 [0.3, 0.5]L/min。"
        "属正常运行范围内的趋势变化，持续跟踪即可。",
        "raisedAt": _ts(0.5),
        "status": "已确认",
        "ruleVersion": "rules/v1.2",
        "dataSource": "simulated",
    },
]

DEMO_WARNING_STATS: dict[str, int] = {
    "critical": 0,
    "major": 2,
    "minor": 2,
    "info": 1,
}


# ----------------------------------------------------------------------
# 首页概览
# ----------------------------------------------------------------------

DEMO_OVERVIEW: dict = {
    "healthDistribution": DEMO_HEALTH_DISTRIBUTION,
    "trend": DEMO_TREND,
    "totalEquipment": 8,
    "runningEquipment": 8,
    "totalWarnings": 5,
    "avgHealth": 80.9,
}


# ----------------------------------------------------------------------
# 设备详情辅助
# ----------------------------------------------------------------------


def _find_device(equipment_id: str) -> dict | None:
    for d in DEMO_DEVICES:
        if d["id"] == equipment_id or d["code"] == equipment_id:
            return d
    return None


def DEMO_EQUIPMENT_DETAIL(equipment_id: str) -> dict | None:
    """返回设备详情（含传感器读数）。"""
    dev = _find_device(equipment_id)
    if dev is None:
        return None
    # 关联预警
    related = [w for w in DEMO_WARNINGS if w["equipmentId"] == dev["id"]]
    return {
        **dev,
        "warnings": related,
        "rul": {
            "estimable": dev["healthScore"] < 80,
            "remainingDays": max(0, int((dev["healthScore"] - 40) * 3.5))
            if dev["healthScore"] < 80
            else None,
            "confidence": "low" if dev["healthScore"] < 60 else "medium",
            "modelVersion": "baseline-v0",
        },
        "diagnosis": {
            "verdict": "degraded" if dev["healthScore"] < 80 else "normal",
            "evidence": f"健康分 {dev['healthScore']}，"
            + (f"关联预警 {len(related)} 条" if related else "无活跃预警"),
            "ruleVersion": "rules/v1.2",
            "dataSource": "simulated",
        },
    }


def DEMO_DIAGNOSIS_DETAIL(diagnosis_id: str) -> dict | None:
    """返回诊断详情。"""
    return {
        "id": diagnosis_id,
        "equipmentId": "SG-001",
        "equipmentName": "蒸汽发生器 A",
        "verdict": "degraded",
        "confidence": "medium",
        "evidence": [
            "管束压差 1.85MPa，7 天上升 14%，逼近限值 2.0MPa",
            "健康分从 72 降至 58，降幅 19%",
            "关联预警 2 条（major×2）",
        ],
        "recommendation": "建议在下次停堆换料期间进行传热管涡流检测（ECT），"
        "重点检查 U 弯区域管壁减薄与微小裂纹。当前可维持运行但需加密监测频次至每 4 小时一次。",
        "ruleVersion": "rules/v1.2",
        "modelVersion": "baseline-v0",
        "dataSource": "simulated",
        "createdAt": _ts(2.5),
    }


# ----------------------------------------------------------------------
# 报告列表
# ----------------------------------------------------------------------

DEMO_REPORTS: list[dict] = [
    {
        "id": "RPT-2026-001",
        "title": "SG-001 蒸汽发生器 A 月度健康评估报告",
        "type": "health_assessment",
        "equipmentId": "SG-001",
        "period": "2026-10",
        "createdAt": _ts(0.5),
        "status": "已生成",
        "author": "系统自动生成",
    },
    {
        "id": "RPT-2026-002",
        "title": "一回路冷却剂系统周度运行分析",
        "type": "operation_analysis",
        "equipmentId": None,
        "period": "2026-W44",
        "createdAt": _ts(0.2),
        "status": "已生成",
        "author": "系统自动生成",
    },
    {
        "id": "RPT-2026-003",
        "title": "全厂设备健康度季度汇总",
        "type": "quarterly_summary",
        "equipmentId": None,
        "period": "2026-Q4",
        "createdAt": _ts(1.0),
        "status": "已生成",
        "author": "系统自动生成",
    },
]
