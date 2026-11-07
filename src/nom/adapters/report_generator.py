"""报告生成器适配器（F-REP-01、F-ANL-01/02、C-DATA-02）。

综合报告生成与归档 + 设备利用率/节能/碳减排分析。
"""

from __future__ import annotations

import html
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nom.adapters.fusion import FusionResult
from nom.adapters.health_scorer import HealthLevel, HealthScore
from nom.adapters.rul_predictor import RulEstimate
from nom.adapters.warning_engine import WarningReport
from nom.domain.config_schema import AnalysisParams
from nom.ports.clock import Clock

__all__ = [
    "ReportMeta",
    "ReportContent",
    "Report",
    "generate_report",
    "compute_analysis",
    "ReportRepository",
]

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

_DISCLAIMER = (
    "本报告由核电智能运维平台自动生成，仅供参考。"
    "诊断结论与预警信息不作为生产控制指令。"
    "如需操作，请按正式规程并经值长/运行人员确认。"
)
"""固定免责声明。"""


# ---------------------------------------------------------------------------
# 值对象：报告元信息
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ReportMeta:
    """报告元信息（不可变）。"""

    title: str
    period_start: datetime
    period_end: datetime
    generated_at: datetime
    generated_by: str
    model_version: str
    feature_version: str
    rule_version: str | None
    data_source: str
    platform: str
    platform_version: str
    disclaimer: str = _DISCLAIMER


# ---------------------------------------------------------------------------
# 值对象：报告内容
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ReportContent:
    """报告内容（不可变）。"""

    summary: str
    equipment_count: int
    diagnoses_count: int
    warnings_count: int
    health_distribution: dict[str, int]
    top_risk_equipments: tuple[tuple[str, float], ...]
    energy_savings: dict[str, float]
    carbon_reduction: dict[str, float]
    utilization_rate: float

    def to_dict(self) -> dict[str, object]:
        """返回可序列化字典。"""
        return {
            "summary": self.summary,
            "equipment_count": self.equipment_count,
            "diagnoses_count": self.diagnoses_count,
            "warnings_count": self.warnings_count,
            "health_distribution": self.health_distribution,
            "top_risk_equipments": list(self.top_risk_equipments),
            "energy_savings": self.energy_savings,
            "carbon_reduction": self.carbon_reduction,
            "utilization_rate": self.utilization_rate,
        }


# ---------------------------------------------------------------------------
# 值对象：报告
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Report:
    """报告（不可变，与 §4.2 ``report`` 表对应）。"""

    meta: ReportMeta
    content: ReportContent

    def to_payload(self) -> dict[str, object]:
        """返回用于入库的 payload 字典。"""
        return {
            "title": self.meta.title,
            "period_start": self.meta.period_start.isoformat(),
            "period_end": self.meta.period_end.isoformat(),
            "generated_at": self.meta.generated_at.isoformat(),
            "generated_by": self.meta.generated_by,
            "model_version": self.meta.model_version,
            "feature_version": self.meta.feature_version,
            "rule_version": self.meta.rule_version,
            "data_source": self.meta.data_source,
            "content": json.dumps(self.content.to_dict(), ensure_ascii=False),
        }

    def to_html(self) -> str:
        """HTML 预览（含元信息页脚 + 免责声明）。"""
        c = self.content
        m = self.meta

        health_rows = ""
        for level, count in c.health_distribution.items():
            health_rows += f"<tr><td>{html.escape(level)}</td><td>{count}</td></tr>\n"

        risk_rows = ""
        for eq_id, score in c.top_risk_equipments:
            risk_rows += f"<tr><td>{html.escape(eq_id)}</td><td>{score:.1f}</td></tr>\n"

        html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{html.escape(m.title)}</title>
<style>
body {{ font-family: 'Microsoft YaHei', sans-serif; margin: 40px; }}
h1 {{ color: #2c3e50; }}
table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
th, td {{ border: 1px solid #bdc3c7; padding: 8px; text-align: left; }}
th {{ background-color: #ecf0f1; }}
.footer {{ margin-top: 40px; padding-top: 20px; border-top: 1px solid #bdc3c7; font-size: 12px; color: #7f8c8d; }}
</style>
</head>
<body>
<h1>{html.escape(m.title)}</h1>
<p><strong>报告期间：</strong>{m.period_start.strftime("%Y-%m-%d")} 至 {m.period_end.strftime("%Y-%m-%d")}</p>
<p><strong>生成时间：</strong>{m.generated_at.strftime("%Y-%m-%d %H:%M:%S")}</p>

<h2>摘要</h2>
<p>{html.escape(c.summary)}</p>

<h2>关键指标</h2>
<table>
<tr><th>指标</th><th>数值</th></tr>
<tr><td>设备数</td><td>{c.equipment_count}</td></tr>
<tr><td>诊断数</td><td>{c.diagnoses_count}</td></tr>
<tr><td>预警数</td><td>{c.warnings_count}</td></tr>
<tr><td>设备利用率</td><td>{c.utilization_rate * 100:.1f}%</td></tr>
</table>

<h2>健康分布</h2>
<table>
<tr><th>等级</th><th>数量</th></tr>
{health_rows}
</table>

<h2>Top 风险设备</h2>
<table>
<tr><th>设备ID</th><th>健康分</th></tr>
{risk_rows}
</table>

<h2>节能与碳减排</h2>
<ul>
<li>预计年节能量：{c.energy_savings.get("kwh", 0):.0f} kWh</li>
<li>预计年节省电费：{c.energy_savings.get("cost", 0):.0f} 元</li>
<li>预计年碳减排：{c.carbon_reduction.get("co2", 0):.0f} kg CO₂</li>
</ul>

<div class="footer">
<p><strong>平台信息：</strong>{html.escape(m.platform)} {html.escape(m.platform_version)}</p>
<p><strong>模型版本：</strong>{html.escape(m.model_version)} | <strong>特征版本：</strong>{html.escape(m.feature_version)}</p>
<p><strong>免责声明：</strong>{html.escape(m.disclaimer)}</p>
</div>
</body>
</html>"""
        return html_doc

    @classmethod
    def empty(cls) -> Report:
        """空报告（占位用）。"""
        return cls(
            meta=ReportMeta(
                title="空报告",
                period_start=datetime.now(),
                period_end=datetime.now(),
                generated_at=datetime.now(),
                generated_by="system",
                model_version="0.0.0",
                feature_version="0.0.0",
                rule_version=None,
                data_source="unknown",
                platform="unknown",
                platform_version="0.0.0",
            ),
            content=ReportContent(
                summary="",
                equipment_count=0,
                diagnoses_count=0,
                warnings_count=0,
                health_distribution={},
                top_risk_equipments=(),
                energy_savings={},
                carbon_reduction={},
                utilization_rate=0.0,
            ),
        )


# ---------------------------------------------------------------------------
# 分析计算
# ---------------------------------------------------------------------------


def compute_analysis(
    diagnoses: tuple[FusionResult, ...],
    health_scores: tuple[tuple[str, HealthScore], ...],
    warnings: WarningReport,
    params: AnalysisParams,
) -> dict[str, float]:
    """计算分析指标（利用率/节能/碳减排）。

    大屏/分析/报告三处数字一致（AC-ANL-02）。
    """
    # 设备利用率 = 正常运行时间 / 总时间
    # 简化：用健康分 ≥ 80 的设备比例
    if health_scores:
        healthy_count = sum(1 for _, s in health_scores if s.score >= 80.0)
        utilization_rate = healthy_count / len(health_scores)
    else:
        utilization_rate = 0.0

    # 节能 = target_efficiency * annual_hours * electricity_price
    kwh = params.target_efficiency * params.annual_hours * 1000  # 假设 1000kW 基准
    cost = kwh * params.electricity_price
    co2 = kwh * params.carbon_factor

    return {
        "utilization_rate": utilization_rate,
        "kwh": kwh,
        "cost": cost,
        "co2": co2,
    }


# ---------------------------------------------------------------------------
# 报告生成
# ---------------------------------------------------------------------------


def generate_report(
    period_start: datetime,
    period_end: datetime,
    diagnoses: tuple[FusionResult, ...],
    health_scores: tuple[tuple[str, HealthScore], ...],
    warnings: WarningReport,
    analysis_params: AnalysisParams,
    meta: ReportMeta,
) -> Report:
    """生成综合报告。

    统计设备数、诊断数、预警数、健康分布、Top-N 风险设备、
    利用率、节能、碳减排。
    """
    # 设备数：health_scores 的元组格式为 (eq_id, HealthScore)
    equipment_ids = set()
    for eq_id, _ in health_scores:
        equipment_ids.add(eq_id)
    for d in diagnoses:
        equipment_ids.add(d.equipment_id)
    equipment_count = len(equipment_ids) if equipment_ids else len(health_scores)

    # 诊断数
    diagnoses_count = len(diagnoses)

    # 预警数
    warnings_count = warnings.size()

    # 健康分布
    health_dist: dict[str, int] = {
        "HEALTHY": 0,
        "DEGRADED": 0,
        "AT_RISK": 0,
        "CRITICAL": 0,
        "FAILED": 0,
    }
    for _, score in health_scores:
        level_name = score.level.value.upper()
        if level_name in health_dist:
            health_dist[level_name] += 1
        else:
            health_dist[level_name] = 1

    # Top-N 风险设备（按健康分排序，取最低的 5 个）
    sorted_scores = sorted(health_scores, key=lambda x: x[1].score)
    top_risk = tuple((eq_id, s.score) for eq_id, s in sorted_scores[:5])

    # 分析指标
    analysis = compute_analysis(diagnoses, health_scores, warnings, analysis_params)

    # 摘要
    summary_lines = [
        f"报告期间共监测 {equipment_count} 台设备。",
        f"完成诊断 {diagnoses_count} 次，生成预警 {warnings_count} 条。",
        f"设备利用率 {analysis['utilization_rate'] * 100:.1f}%。",
        f"预计年节能量 {analysis['kwh']:.0f} kWh，节省电费 {analysis['cost']:.0f} 元。",
    ]
    summary = " ".join(summary_lines)

    content = ReportContent(
        summary=summary,
        equipment_count=equipment_count,
        diagnoses_count=diagnoses_count,
        warnings_count=warnings_count,
        health_distribution=health_dist,
        top_risk_equipments=top_risk,
        energy_savings={"kwh": analysis["kwh"], "cost": analysis["cost"]},
        carbon_reduction={"co2": analysis["co2"]},
        utilization_rate=analysis["utilization_rate"],
    )

    return Report(meta=meta, content=content)


# ---------------------------------------------------------------------------
# 报告仓储
# ---------------------------------------------------------------------------


class ReportRepository:
    """报告仓储（写 ``report`` 表）。

    写队列可选，不注入时直接写（同步测试模式）。
    """

    __slots__ = ("_db_path", "_clock", "_write_queue")

    def __init__(
        self,
        db_path: Path,
        clock: Clock,
        write_queue=None,
    ) -> None:
        self._db_path = db_path
        self._clock = clock
        self._write_queue = write_queue

    def save(self, report: Report) -> None:
        """INSERT 报告。"""

        now_iso = self._clock.now_utc().isoformat()

        def _op(conn):
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO report (id, title, period_start, period_end, content,
                                    model_version, generated_by, generated_at, data_source,
                                    created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"R{report.meta.generated_at.timestamp():.0f}",
                    report.meta.title,
                    report.meta.period_start.isoformat(),
                    report.meta.period_end.isoformat(),
                    json.dumps(report.content.to_dict(), ensure_ascii=False),
                    report.meta.model_version,
                    report.meta.generated_by,
                    report.meta.generated_at.isoformat(),
                    report.meta.data_source,
                    now_iso,
                    now_iso,
                ),
            )

        if self._write_queue is not None:
            self._write_queue.submit(_op)
        else:
            import sqlite3

            conn = sqlite3.connect(self._db_path)
            try:
                _op(conn)
                conn.commit()
            finally:
                conn.close()

    def get(self, report_id: str) -> Report | None:
        """查询报告。"""
        import sqlite3

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT title, period_start, period_end, content,
                       model_version, generated_by, generated_at, data_source
                FROM report WHERE id = ?
                """,
                (report_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_report(report_id, row)
        finally:
            conn.close()

    def get_latest(self, limit: int = 10) -> tuple[Report, ...]:
        """查询最新报告。"""
        import sqlite3

        conn = sqlite3.connect(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, title, period_start, period_end, content,
                       model_version, generated_by, generated_at, data_source
                FROM report
                ORDER BY generated_at DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = cursor.fetchall()
            results = []
            for row in rows:
                results.append(self._row_to_report(row[0], row[1:]))
            return tuple(results)
        finally:
            conn.close()

    def _row_to_report(self, report_id: str, row: tuple) -> Report:
        """将数据库行转换为 Report。"""
        (
            title,
            period_start_str,
            period_end_str,
            content_json,
            model_version,
            generated_by,
            generated_at_str,
            data_source,
        ) = row

        content_data = json.loads(content_json)
        content = ReportContent(
            summary=content_data.get("summary", ""),
            equipment_count=content_data.get("equipment_count", 0),
            diagnoses_count=content_data.get("diagnoses_count", 0),
            warnings_count=content_data.get("warnings_count", 0),
            health_distribution=content_data.get("health_distribution", {}),
            top_risk_equipments=tuple(
                tuple(item) for item in content_data.get("top_risk_equipments", [])
            ),
            energy_savings=content_data.get("energy_savings", {}),
            carbon_reduction=content_data.get("carbon_reduction", {}),
            utilization_rate=content_data.get("utilization_rate", 0.0),
        )

        meta = ReportMeta(
            title=title,
            period_start=datetime.fromisoformat(period_start_str),
            period_end=datetime.fromisoformat(period_end_str),
            generated_at=datetime.fromisoformat(generated_at_str),
            generated_by=generated_by,
            model_version=model_version,
            feature_version="1.0.0",
            rule_version=None,
            data_source=data_source,
            platform="unknown",
            platform_version="0.0.0",
        )

        return Report(meta=meta, content=content)
