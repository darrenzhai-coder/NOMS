"""数据集写入端口（F-DATA-03、ADR-0007 §5）。

本模块只定义跨层契约，只允许依赖标准库与 ``nom.domain`` 值对象；
禁止导入 pyarrow 或任何 ``nom.adapters`` 实现（C-ARCH-01/02/05）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from nom.domain.dataset import GeneratedDataset
from nom.domain.scenario import ScenarioSpec

__all__ = [
    "FileDigest",
    "DatasetWriteResult",
    "DatasetWriter",
    "ParquetRow",
    "SCENARIO_ID_PATTERN",
    "validate_scenario_id",
]


#: scenario.id 只允许小写 ASCII、数字、下划线与短横线，最长 64 字符。
SCENARIO_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def validate_scenario_id(value: str) -> str:
    """校验 ``scenario.id`` 可作为文件名前缀；不合法时抛 ``ValueError``。"""
    if not isinstance(value, str) or not SCENARIO_ID_PATTERN.fullmatch(value):
        raise ValueError(
            f"非法 scenario.id：{value!r}；"
            "必须匹配 ^[a-z0-9][a-z0-9_-]{0,63}$"
        )
    return value


@dataclass(frozen=True, slots=True)
class FileDigest:
    """单个产物文件的摘要。

    ``path`` 为相对输出目录的文件名，不含绝对路径，保证产物可迁移且确定性。
    """

    path: str
    sha256: str
    rows: int


@dataclass(frozen=True, slots=True)
class DatasetWriteResult:
    """数据集写入结果。"""

    files: tuple[FileDigest, ...]
    total_rows: int


@dataclass(frozen=True, slots=True)
class ParquetRow:
    """ADR-0007 §1 规定的 7 列行视图（跨层禁裸 dict，C-ARCH-03）。"""

    equipment_id: str
    sensor_id: str
    metric: str
    observed_at: str
    value: float
    quality: str
    unit: str


@runtime_checkable
class DatasetWriter(Protocol):
    """数据集写入端口。

    实现方负责把内存数据集落成 Parquet 与配套 ``schema.json`` /
    ``manifest.json``；业务层只依赖本协议。
    """

    def write(
        self,
        dataset: GeneratedDataset,
        scenario: ScenarioSpec,
        out_dir: Path,
    ) -> DatasetWriteResult:
        """写入数据集并返回各产物摘要。"""
        ...