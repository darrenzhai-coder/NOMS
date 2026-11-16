"""预警应用服务（F-WARN-02，承接 GB/T 46129 6.3.5）。

提供预警定期汇总/分类管理/评估反馈。
不直接访问外部资源，所有依赖经端口注入。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from nom.domain.warning import WarningRecord, WarningStatus
from nom.ports.clock import Clock

if TYPE_CHECKING:
    from nom.ports.warning_repository import WarningRepository

__all__ = ["WarningService", "WarningSummary", "WarningEvaluation"]


@dataclass(frozen=True, slots=True)
class WarningSummary:
    """预警汇总结果（不可变）。"""

    generated_at: datetime
    by_status: dict[str, int]
    by_severity: dict[str, int]
    by_type: dict[str, int]
    total_count: int
    active_count: int
    acknowledged_count: int
    resolved_count: int
    silenced_count: int


@dataclass(frozen=True, slots=True)
class WarningEvaluation:
    """预警评估结果（不可变）。"""

    generated_at: datetime
    period_hours: int | None
    total_warnings: int
    resolved_count: int
    with_feedback_count: int
    feedback_rate: float  # 反馈率 = 有反馈的解决数 / 总解决数
    average_feedback_words: float  # 平均反馈字数


@dataclass(frozen=True, slots=True)
class WarningService:
    """预警应用服务（F-WARN-02）。

    提供预警确认/静默/解决/反馈/汇总/评估接口。
    依赖注入 ``WarningRepository`` 端口实现。
    """

    _repo: WarningRepository
    _clock: Clock

    # ------------------------------------------------------------------
    # 状态转换
    # ------------------------------------------------------------------

    def acknowledge(self, warning_id: str, by: str) -> WarningRecord | None:
        """确认预警。

        参数:
            warning_id: 预警 ID
            by: 操作人标识

        返回:
            更新后的预警记录，不存在返回 None
        """
        return self._repo.acknowledge(warning_id, by)

    def silence(self, warning_id: str) -> WarningRecord | None:
        """静默预警。

        参数:
            warning_id: 预警 ID

        返回:
            更新后的预警记录，不存在返回 None
        """
        return self._repo.silence(warning_id)

    def resolve(self, warning_id: str) -> WarningRecord | None:
        """解决预警。

        参数:
            warning_id: 预警 ID

        返回:
            更新后的预警记录，不存在返回 None
        """
        return self._repo.resolve(warning_id)

    def reactivate(self, warning_id: str) -> WarningRecord | None:
        """重新激活预警。

        参数:
            warning_id: 预警 ID

        返回:
            更新后的预警记录，不存在返回 None
        """
        return self._repo.reactivate(warning_id)

    # ------------------------------------------------------------------
    # 评估反馈
    # ------------------------------------------------------------------

    def add_feedback(self, warning_id: str, content: str, by: str) -> WarningRecord | None:
        """添加评估反馈。

        参数:
            warning_id: 预警 ID
            content: 反馈内容
            by: 反馈人标识

        返回:
            更新后的预警记录，不存在返回 None

        抛出:
            ValueError: 反馈内容为空
        """
        if not content.strip():
            raise ValueError("反馈内容不能为空")
        return self._repo.add_feedback(warning_id, content, by)

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------

    def get(self, warning_id: str) -> WarningRecord | None:
        """查询单个预警。"""
        return self._repo.get(warning_id)

    def get_all(self) -> list[WarningRecord]:
        """查询所有预警。"""
        return self._repo.get_all()

    def get_active(self) -> list[WarningRecord]:
        """查询活跃预警。"""
        return self._repo.get_active()

    def get_by_equipment(self, equipment_id: str) -> list[WarningRecord]:
        """按设备查询预警。"""
        return self._repo.get_by_equipment(equipment_id)

    def get_by_status(self, status: WarningStatus) -> list[WarningRecord]:
        """按状态查询预警。"""
        return self._repo.get_by_status(status)

    def get_by_severity(self, severity: str) -> list[WarningRecord]:
        """按严重性查询预警。"""
        return self._repo.get_by_severity(severity)

    # ------------------------------------------------------------------
    # 定期汇总
    # ------------------------------------------------------------------

    def get_summary(self) -> WarningSummary:
        """生成预警汇总。

        返回:
            WarningSummary 含按状态/严重性/类型的统计
        """
        by_status = self._repo.count_by_status()
        by_severity = self._repo.count_by_severity()
        by_type = self._repo.count_by_type()

        total = sum(by_status.values())
        active = by_status.get(WarningStatus.ACTIVE.value, 0)
        acknowledged = by_status.get(WarningStatus.ACKNOWLEDGED.value, 0)
        resolved = by_status.get(WarningStatus.RESOLVED.value, 0)
        silenced = by_status.get(WarningStatus.SILENCED.value, 0)

        return WarningSummary(
            generated_at=self._clock.now_utc(),
            by_status=by_status,
            by_severity=by_severity,
            by_type=by_type,
            total_count=total,
            active_count=active,
            acknowledged_count=acknowledged,
            resolved_count=resolved,
            silenced_count=silenced,
        )

    # ------------------------------------------------------------------
    # 评估反馈
    # ------------------------------------------------------------------

    def evaluate_feedback(self, period_hours: int | None = None) -> WarningEvaluation:
        """评估预警反馈质量。

        评估指标：
        - 反馈率 = 有反馈的解决数 / 总解决数
        - 平均反馈字数

        参数:
            period_hours: 评估窗口（小时），None 表示全量

        返回:
            WarningEvaluation 含评估指标
        """
        from_time = None
        if period_hours is not None:
            from_time = self._clock.now_utc().replace(tzinfo=None) - __import__(
                "datetime"
            ).timedelta(hours=period_hours)

        warnings = self._repo.get_by_time_range(from_time=from_time)

        total = len(warnings)
        resolved = [w for w in warnings if w.status == WarningStatus.RESOLVED]
        resolved_count = len(resolved)

        with_feedback = [w for w in resolved if w.feedback and w.feedback.strip()]
        with_feedback_count = len(with_feedback)

        feedback_rate = (with_feedback_count / resolved_count) if resolved_count > 0 else 0.0

        total_words = sum(len(w.feedback.split()) for w in with_feedback if w.feedback)
        avg_words = (total_words / with_feedback_count) if with_feedback_count > 0 else 0.0

        return WarningEvaluation(
            generated_at=self._clock.now_utc(),
            period_hours=period_hours,
            total_warnings=total,
            resolved_count=resolved_count,
            with_feedback_count=with_feedback_count,
            feedback_rate=round(feedback_rate, 4),
            average_feedback_words=round(avg_words, 2),
        )
