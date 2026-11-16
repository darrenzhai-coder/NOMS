"""预警仓储适配器扩展（F-WARN-02）。

在 ``WarningRepository`` 基础上增加：
- 定期汇总（按设备/故障模式/等级/时间段）
- 分类管理（按严重性/类型/状态）
- 评估反馈（准确率/误报率/漏报率）

所有方法返回 dataclass/Pydantic，禁止裸 dict（C-ARCH-03）。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from nom.adapters.warning_types import (
    SummaryBucket,
    WarningClassification,
    WarningEvaluation,
    WarningSummary,
)
from nom.db.engine import connect_readonly
from nom.ports.clock import Clock

__all__ = ["WarningRepositoryExt"]


class WarningRepositoryExt:
    """预警仓储扩展（F-WARN-02）。

    在 ``WarningRepository`` 基础上增加汇总/分类/评估方法。
    不直接继承，避免与写队列装配冲突；由 ``bootstrap`` 装配时统一注入。
    """

    __slots__ = ("_db_path", "_clock")

    def __init__(self, db_path: Path, clock: Clock) -> None:
        self._db_path = db_path
        self._clock = clock

    # ------------------------------------------------------------------
    # 定期汇总
    # ------------------------------------------------------------------

    def summarize_by_dimension(
        self,
        dimension: str,
        bucket: SummaryBucket,
        hours_back: int = 168,
    ) -> WarningSummary:
        """按维度汇总预警。

        Args:
            dimension: 汇总维度，可选 "equipment" / "fault_mode" / "level"。
            bucket: 时间桶。
            hours_back: 回溯小时数。

        Returns:
            WarningSummary 含按维度分组的统计行。
        """
        allowed = {"equipment", "fault_mode", "level"}
        if dimension not in allowed:
            raise ValueError(f"dimension 必须为 {allowed}，收到: {dimension}")

        now = self._clock.now_utc()
        since = now - timedelta(hours=hours_back)
        conn = connect_readonly(self._db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT
                    {self._dim_column(dimension)},
                    {self._bucket_expr(bucket, "last_seen_at")},
                    status,
                    COUNT(*) AS cnt
                FROM warning
                WHERE datetime(last_seen_at) >= datetime(?)
                GROUP BY {self._dim_column(dimension)}, {self._bucket_expr(bucket, "last_seen_at")}, status
                """,
                (since.isoformat(),),
            )
            rows = cursor.fetchall()
            return self._build_summary(dimension, bucket, rows, now)
        finally:
            conn.close()

    @staticmethod
    def _dim_column(dimension: str) -> str:
        mapping = {
            "equipment": "equipment_id",
            "fault_mode": "fault_mode_code",
            "level": "level",
        }
        return mapping[dimension]

    @staticmethod
    def _bucket_expr(bucket: SummaryBucket, column: str) -> str:
        if bucket == SummaryBucket.HOURLY:
            return f"strftime('%Y-%m-%d %H:00', {column})"
        if bucket == SummaryBucket.DAILY:
            return f"strftime('%Y-%m-%d', {column})"
        if bucket == SummaryBucket.WEEKLY:
            return f"strftime('%Y-W%W', {column})"
        return f"strftime('%Y-%m', {column})"

    @staticmethod
    def _build_summary(
        dimension: str,
        bucket: SummaryBucket,
        rows: tuple[tuple[str, str, str, int], ...],
        now: datetime,
    ) -> WarningSummary:
        """将扁平行聚合为 SummaryRow 列表。"""
        from nom.adapters.warning_types import SummaryRow

        agg: dict[tuple[str, str], dict[str, int]] = {}
        for dim_val, bucket_val, status, cnt in rows:
            key = (dim_val, bucket_val)
            entry = agg.setdefault(key, {"active": 0, "acknowledged": 0, "resolved": 0})
            entry[status] = entry.get(status, 0) + cnt

        summary_rows: list[SummaryRow] = []
        for (dim_val, bucket_val), counts in sorted(agg.items()):
            total = counts["active"] + counts["acknowledged"] + counts["resolved"]
            summary_rows.append(
                SummaryRow(
                    dimension=dim_val,
                    bucket=bucket_val,
                    active_count=counts["active"],
                    acknowledged_count=counts["acknowledged"],
                    resolved_count=counts["resolved"],
                    total_count=total,
                )
            )
        return WarningSummary(
            generated_at=now,
            bucket=bucket,
            dimension=dimension,
            rows=tuple(summary_rows),
        )

    # ------------------------------------------------------------------
    # 分类管理
    # ------------------------------------------------------------------

    def classify_by(self, category_by: str) -> WarningClassification:
        """按类别分类预警。

        Args:
            category_by: "severity" / "type" / "status"。

        Returns:
            WarningClassification 含分类统计。
        """
        allowed = {"severity", "type", "status"}
        if category_by not in allowed:
            raise ValueError(f"category_by 必须为 {allowed}，收到: {category_by}")

        conn = connect_readonly(self._db_path)
        try:
            cursor = conn.cursor()
            column = {"severity": "level", "type": "type", "status": "status"}[category_by]
            cursor.execute(
                f"""
                SELECT
                    {column},
                    status,
                    COUNT(*) AS cnt
                FROM warning
                GROUP BY {column}, status
                """,
            )
            rows = cursor.fetchall()
            return self._build_classification(category_by, rows, self._clock.now_utc())
        finally:
            conn.close()

    @staticmethod
    def _build_classification(
        category_by: str,
        rows: tuple[tuple[str, str, int], ...],
        now: datetime,
    ) -> WarningClassification:
        """将扁平行聚合为 ClassificationRow 列表。"""
        from nom.adapters.warning_types import ClassificationRow

        agg: dict[str, dict[str, int]] = {}
        total_all = 0
        for cat_val, status, cnt in rows:
            entry = agg.setdefault(cat_val, {"active": 0, "total": 0})
            entry["total"] += cnt
            if status == "active":
                entry["active"] += cnt
            total_all += cnt

        class_rows: list[ClassificationRow] = []
        for cat_val, counts in sorted(agg.items()):
            pct = (counts["total"] / total_all * 100) if total_all > 0 else 0.0
            class_rows.append(
                ClassificationRow(
                    category=category_by,
                    category_value=cat_val,
                    count=counts["total"],
                    active_count=counts["active"],
                    percentage=round(pct, 2),
                )
            )
        return WarningClassification(
            generated_at=now,
            category_by=category_by,
            rows=tuple(class_rows),
        )

    # ------------------------------------------------------------------
    # 评估反馈
    # ------------------------------------------------------------------

    def _with_status(self, where: str, status: str) -> str:
        """在已有 WHERE 子句上追加状态条件。"""
        if where:
            return f"{where} AND status = '{status}'"
        return f"WHERE status = '{status}'"

    def evaluate(
        self,
        period_hours: int | None = None,
        rule_version: str | None = None,
        model_version: str | None = None,
    ) -> WarningEvaluation:
        """评估预警质量（准确率/误报率/漏报率）。

        评估逻辑（G15 自动指标方案）：
        - 准确率 = 有效解决数 / 总解决数
        - 误报率 = 解决后无重复触发数 / 总解决数
        - 漏报率 = 未解决但已过期数 / 总 ACTIVE 数

        Args:
            period_hours: 评估窗口（小时），None 表示全量。
            rule_version: 按规则版本过滤。
            model_version: 按模型版本过滤。

        Returns:
            WarningEvaluation 含评估指标。
        """
        now = self._clock.now_utc()
        conn = connect_readonly(self._db_path)
        try:
            cursor = conn.cursor()
            where, params = self._build_eval_where(period_hours, rule_version, model_version, now)

            # 总数
            total_where = where if where else ""
            cursor.execute(f"SELECT COUNT(*) FROM warning {total_where}", params)
            total = cursor.fetchone()[0] or 0

            # 解决数
            resolved_where = self._with_status(where, "resolved")
            cursor.execute(
                f"SELECT COUNT(*) FROM warning {resolved_where}",
                params,
            )
            resolved = cursor.fetchone()[0] or 0

            # 有效解决（有 handle_note 且非空）
            valid_where = (
                f"{resolved_where} AND handle_note IS NOT NULL AND trim(handle_note) != ''"
            )
            cursor.execute(
                f"SELECT COUNT(*) FROM warning {valid_where}",
                params,
            )
            valid = cursor.fetchone()[0] or 0

            # 误报：解决后 24h 内无重复触发
            fp_where = self._with_status(where, "resolved")
            cursor.execute(
                f"""
                SELECT COUNT(*) FROM warning w
                {fp_where}
                  AND NOT EXISTS (
                    SELECT 1 FROM warning w2
                    WHERE w2.equipment_id = w.equipment_id
                      AND w2.fault_mode_code = w.fault_mode_code
                      AND w2.status = 'active'
                      AND datetime(w2.last_seen_at) > datetime(w.handled_at)
                  )
                """,
                params,
            )
            fp = cursor.fetchone()[0] or 0

            # 漏报：ACTIVE 但 last_seen_at 早于 7 天前（窗口按注入时钟计算）
            fn_where = self._with_status(where, "active")
            fn_cutoff = now - timedelta(days=7)
            cursor.execute(
                f"""
                SELECT COUNT(*) FROM warning {fn_where}
                  AND datetime(last_seen_at) < datetime(?)
                """,
                (*params, fn_cutoff.isoformat()),
            )
            fn = cursor.fetchone()[0] or 0

            from nom.adapters.warning_types import EvaluationMetrics

            metrics = EvaluationMetrics(
                accuracy=(valid / resolved) if resolved > 0 else 0.0,
                false_positive_rate=(fp / resolved) if resolved > 0 else 0.0,
                false_negative_rate=(fn / total) if total > 0 else 0.0,
                total_warnings=total,
                resolved_count=resolved,
                valid_resolutions=valid,
                false_positives=fp,
                false_negatives=fn,
            )
            return WarningEvaluation(
                generated_at=now,
                metrics=metrics,
                rule_version=rule_version,
                model_version=model_version,
            )
        finally:
            conn.close()

    @staticmethod
    def _build_eval_where(
        period_hours: int | None,
        rule_version: str | None,
        model_version: str | None,
        now: datetime,
    ) -> tuple[str, tuple[Any, ...]]:
        """构造 WHERE 子句与参数（时间窗口由注入时钟计算，禁止用 SQLite ``now``）。"""
        parts: list[str] = []
        params: list[Any] = []
        if period_hours is not None:
            parts.append("datetime(last_seen_at) >= datetime(?)")
            params.append((now - timedelta(hours=period_hours)).isoformat())
        if rule_version is not None:
            parts.append("rule_version = ?")
            params.append(rule_version)
        if model_version is not None:
            parts.append("rule_version LIKE ?")
            params.append(f"%{model_version}%")
        where = f"WHERE {' AND '.join(parts)}" if parts else ""
        return where, tuple(params)
