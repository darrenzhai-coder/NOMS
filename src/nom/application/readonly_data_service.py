"""只读数据查询应用服务（F-DATA-02、ADR-0016、GB/T 46129 7.4.2.3/7.4.2.5）。

负责参数校验、分页换算与契约版本元数据；不做 I/O。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from nom.ports.readonly_data import (
    EquipmentRecord,
    ReadonlyDataRepository,
)

__all__ = [
    "API_VERSION",
    "MAX_PAGE_SIZE",
    "QueryResult",
    "ReadonlyDataService",
    "SCHEMA_VERSION",
    "ValidationError",
]

#: URL 主版本；破坏性变更必须提升（ADR-0016 §2）。
API_VERSION = "v1"

#: 响应载荷结构版本；字段删除/改语义/改类型必须提升。
SCHEMA_VERSION = "1.0"

MAX_PAGE_SIZE = 200


class ValidationError(ValueError):
    """查询参数非法。"""


@dataclass(frozen=True, slots=True)
class QueryResult:
    """一页查询结果与契约元数据。"""

    items: tuple[object, ...]
    total: int
    page: int
    page_size: int

    def meta(self) -> dict[str, object]:
        """返回版本与分页元数据（供 API 层合并到响应载荷）。"""
        return {
            "api_version": API_VERSION,
            "schema_version": SCHEMA_VERSION,
            "total": self.total,
            "page": self.page,
            "page_size": self.page_size,
        }


class ReadonlyDataService:
    """只读数据查询服务。"""

    __slots__ = ("_repo",)

    def __init__(self, repository: ReadonlyDataRepository) -> None:
        self._repo = repository

    # ------------------------------------------------------------------
    # 设备
    # ------------------------------------------------------------------
    def list_equipment(
        self,
        *,
        system_id: str | None = None,
        code: str | None = None,
        name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> QueryResult:
        """分页查询设备。"""
        offset, limit = _page_window(page, page_size)
        rows, total = self._repo.list_equipment(
            system_id=_blank_to_none(system_id),
            code=_blank_to_none(code),
            name=_blank_to_none(name),
            offset=offset,
            limit=limit,
        )
        return QueryResult(rows, total, page, page_size)

    def get_equipment(self, equipment_id: str) -> EquipmentRecord | None:
        """查询单设备。"""
        if not equipment_id.strip():
            raise ValidationError("equipment_id 不能为空")
        return self._repo.get_equipment(equipment_id.strip())

    # ------------------------------------------------------------------
    # 时序 / 质量
    # ------------------------------------------------------------------
    def query_time_series(
        self,
        *,
        equipment_id: str,
        sensor_ids: tuple[str, ...] = (),
        start: datetime,
        end: datetime,
        page: int = 1,
        page_size: int = 100,
    ) -> QueryResult:
        """分页查询时序数据。"""
        _validate_window(start, end)
        offset, limit = _page_window(page, page_size)
        if not equipment_id.strip():
            raise ValidationError("equipment_id 不能为空")
        rows, total = self._repo.query_time_series(
            equipment_id=equipment_id.strip(),
            sensor_ids=tuple(item.strip() for item in sensor_ids if item.strip()),
            start=start.astimezone(UTC),
            end=end.astimezone(UTC),
            offset=offset,
            limit=limit,
        )
        return QueryResult(rows, total, page, page_size)

    def query_quality(
        self,
        *,
        equipment_id: str,
        sensor_id: str | None = None,
        start: datetime,
        end: datetime,
        page: int = 1,
        page_size: int = 100,
    ) -> QueryResult:
        """分页查询质量位。"""
        _validate_window(start, end)
        offset, limit = _page_window(page, page_size)
        if not equipment_id.strip():
            raise ValidationError("equipment_id 不能为空")
        rows, total = self._repo.query_quality(
            equipment_id=equipment_id.strip(),
            sensor_id=_blank_to_none(sensor_id),
            start=start.astimezone(UTC),
            end=end.astimezone(UTC),
            offset=offset,
            limit=limit,
        )
        return QueryResult(rows, total, page, page_size)


def _page_window(page: int, page_size: int) -> tuple[int, int]:
    if page < 1:
        raise ValidationError(f"page 必须 >= 1，当前值: {page}")
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise ValidationError(f"page_size 必须在 1..{MAX_PAGE_SIZE}，当前值: {page_size}")
    return (page - 1) * page_size, page_size


def _validate_window(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValidationError("start/end 必须带时区（UTC ISO 8601）")
    if start >= end:
        raise ValidationError("start 必须早于 end")


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None
