"""数据源端口（C-ARCH-04）。

所有外部数据输入（仿真、回放、文件导入）必须经本端口注入，
业务代码不得直接 import Parquet/DuckDB/文件 I/O。
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

__all__ = [
    "DataSource",
    "DataSourceKind",
    "DataPoint",
    "TelemetryBatch",
    "DataSourceError",
]


class DataSourceKind(str):
    """数据源类型标识。"""

    SIMULATED = "simulated"
    REPLAY = "replay"
    LIVE_FILE = "live_file"
    # 外部只读数据源（F-DATA-05、ADR-0010）
    DCS = "dcs"
    THIRD_PARTY = "third_party"
    FILE_DROP = "file_drop"


@dataclass(frozen=True, slots=True)
class DataPoint:
    """单个遥测数据点（与 domain.dataset.DataPoint 对应，但属于端口层）。"""

    sensor_id: str
    metric: str
    observed_at: datetime
    value: float
    #: 质量位，取值见 ``nom.domain.quality.QUALITY_VALUES``；
    #: 数据源未提供质量信息时为 ``unknown``，禁止默认成 ``good``（ADR-0007 §2）。
    quality: str = "unknown"
    #: 时间标签来源：``ntp`` / ``local``（F-SYS-10、ADR-0017）。
    time_source: str = "local"


@dataclass(frozen=True, slots=True)
class TelemetryBatch:
    """一批遥测数据（来自一个设备、一个时间窗口）。"""

    equipment_id: str
    window_start: datetime
    window_end: datetime
    points: tuple[DataPoint, ...]
    #: 质量位来源：``present`` 表示数据源显式提供；``absent`` 表示回填
    #: ``unknown``。统计与验收禁止把 ``absent`` 计入 ``good``（ADR-0007 §2）。
    quality_source: str = "absent"


class DataSourceError(Exception):
    """数据源异常。"""

    def __init__(self, source: str, message: str, *, detail: object = None) -> None:
        self.source = source
        self.message = message
        self.detail = detail
        super().__init__(f"[{source}] {message}")


@runtime_checkable
class DataSource(Protocol):
    """数据源端口。

    实现方负责从具体来源（仿真生成器、回放 Parquet、监控文件）
    按时间区间读取遥测数据。
    """

    @property
    def kind(self) -> str:
        """返回数据源类型标识。"""
        ...

    @property
    def is_available(self) -> bool:
        """数据源是否可用（文件存在 / 仿真器可启动）。"""
        ...

    def query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """查询指定设备、测点、时间区间的遥测数据。

        参数:
            equipment_id: 设备 ID
            sensor_ids: 测点 ID 元组（空元组表示查询全部）
            start: 起始时间（含）
            end: 结束时间（不含）

        返回:
            TelemetryBatch，points 按 observed_at 升序

        异常:
            DataSourceError: 数据源不可用或查询失败
        """
        ...

    def iter_batches(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
        window_seconds: int = 3600,
    ) -> Iterator[TelemetryBatch]:
        """按窗口迭代查询（适合流式处理）。"""
        ...

    def close(self) -> None:
        """释放资源（文件句柄、仿真器等）。"""
        ...
