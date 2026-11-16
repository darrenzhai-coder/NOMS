"""数据集发布端口（D-08、ADR-0007 §6）。

发布步骤负责把构建产物 ``datasets/generated/<scenario_id>.parquet``
投递为运行侧可消费的 ``<data_dir>/ts/<equipment_id>.parquet``。
本端口只定义契约，文件 I/O 由 adapters 实现。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

__all__ = ["PublishResult", "DatasetPublisher"]


@dataclass(frozen=True, slots=True)
class PublishResult:
    """发布结果（含覆盖标记，便于审计）。"""

    scenario_id: str
    equipment_id: str
    target_parquet: Path
    target_schema: Path | None
    overwritten: bool


@runtime_checkable
class DatasetPublisher(Protocol):
    """数据集发布端口。"""

    def publish(
        self,
        source_dir: Path,
        target_dir: Path,
        *,
        force: bool = False,
    ) -> PublishResult:
        """把 ``source_dir`` 中的单场景产物发布到 ``target_dir``。

        参数:
            source_dir: 生成侧目录，须含 ``manifest.json``、``schema.json``
                与 ``<scenario_id>.parquet``。
            target_dir: 运行侧时序目录（通常为 ``<data_dir>/ts``）。
            force: 目标已存在时是否覆盖；默认拒绝。

        异常:
            FileExistsError: 目标文件已存在且未指定 ``force``。
            ValueError: 清单/schema 非法，或产物含多个 ``equipment_id``。
        """
        ...
