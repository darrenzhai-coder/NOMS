"""应用层：FMEA 查询服务（F-FMEA-01）。

只读服务，不提供在线编辑。条目来自仓储端口，过滤 draft 状态。
"""

from __future__ import annotations

from nom.domain.fmea import FmeaEntry, FmeaRepository

__all__ = ["FmeaService"]


class FmeaService:
    """FMEA 查询服务（只读）。"""

    def __init__(self, repository: FmeaRepository) -> None:
        self._repo = repository

    def get_entry(self, code: str) -> FmeaEntry | None:
        """按 code 查询条目（包含 draft，调用方需自行过滤）。"""
        return self._repo.get_by_code(code)

    def get_approved_entry(self, code: str) -> FmeaEntry | None:
        """按 code 查询已批准条目，draft 返回 None。"""
        entry = self._repo.get_by_code(code)
        return entry if entry and entry.is_approved() else None

    def get_entries_by_equipment_type(self, equipment_type: str) -> tuple[FmeaEntry, ...]:
        """查询适用于某设备类型的所有已批准条目。"""
        return self._repo.get_by_equipment_type(equipment_type)

    def get_all_approved(self) -> tuple[FmeaEntry, ...]:
        """返回所有已批准条目。"""
        return self._repo.get_all_approved()

    def get_all_draft(self) -> tuple[FmeaEntry, ...]:
        """返回所有草稿条目（只读展示）。"""
        return self._repo.get_all_draft()

    def suggest_sensors(self, equipment_type: str) -> tuple[FmeaEntry, ...]:
        """感知终端配置建议：返回某设备类型的所有已批准条目。

        无匹配条目时返回空列表，不得凭空生成。
        """
        return self.get_entries_by_equipment_type(equipment_type)
