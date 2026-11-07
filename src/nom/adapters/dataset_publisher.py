"""数据集发布文件系统适配器（D-08、ADR-0007 §6）。

把生成侧单个场景产物投递为运行侧 ``<equipment_id>.parquet``：

- 从 ``manifest.json`` 读取 ``scenario_id`` 与 ``schema_version``；
- 从 Parquet 的 ``equipment_id`` 列确认首版单设备；
- 默认拒绝覆盖目标文件，``force=True`` 才覆盖；
- ``schema.json`` 一并投递，内容冲突时同样受 ``force`` 约束。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pyarrow.parquet as pq

from nom.application.dataset_publish import (
    ensure_supported_schema,
    target_parquet_name,
    validate_equipment_id,
)
from nom.ports.dataset_publisher import PublishResult
from nom.ports.dataset_writer import validate_scenario_id

__all__ = ["FilesystemDatasetPublisher"]


class FilesystemDatasetPublisher:
    """``DatasetPublisher`` 的文件系统实现。"""

    __slots__ = ()

    def publish(
        self,
        source_dir: Path,
        target_dir: Path,
        *,
        force: bool = False,
    ) -> PublishResult:
        """发布单场景、单设备产物；先做完全部冲突检查再复制。"""
        manifest = self._read_manifest(source_dir)
        scenario_id = str(manifest.get("scenario_id", ""))
        validate_scenario_id(scenario_id)
        schema_version = str(manifest.get("schema_version", ""))
        ensure_supported_schema(schema_version)

        source_parquet = source_dir / f"{scenario_id}.parquet"
        if not source_parquet.is_file():
            raise FileNotFoundError(f"未找到场景数据文件：{source_parquet}")

        equipment_id = self._read_single_equipment_id(source_parquet)
        validate_equipment_id(equipment_id)

        target_dir.mkdir(parents=True, exist_ok=True)
        target_parquet = target_dir / target_parquet_name(equipment_id)
        source_schema = source_dir / "schema.json"
        target_schema = target_dir / "schema.json" if source_schema.is_file() else None

        # 先检查全部冲突，避免只写入一半产物。
        if target_parquet.exists() and not force:
            raise FileExistsError(
                f"目标已存在：{target_parquet}；如需覆盖请显式使用 --force"
            )
        if (
            target_schema is not None
            and target_schema.is_file()
            and target_schema.read_bytes() != source_schema.read_bytes()
            and not force
        ):
            raise FileExistsError(
                f"目标 schema.json 已存在且内容不同：{target_schema}；"
                "如需覆盖请显式使用 --force"
            )

        overwritten = target_parquet.exists()
        shutil.copyfile(source_parquet, target_parquet)
        if target_schema is not None:
            shutil.copyfile(source_schema, target_schema)

        return PublishResult(
            scenario_id=scenario_id,
            equipment_id=equipment_id,
            target_parquet=target_parquet,
            target_schema=target_schema,
            overwritten=overwritten,
        )

    @staticmethod
    def _read_manifest(source_dir: Path) -> dict[str, object]:
        manifest_path = source_dir / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"未找到 manifest.json：{manifest_path}")
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"manifest.json 无法解析：{manifest_path}: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError(f"manifest.json 顶层必须为对象：{manifest_path}")
        return payload

    @staticmethod
    def _read_single_equipment_id(parquet_path: Path) -> str:
        """读取并校验 ``equipment_id`` 列，首版只允许单设备。"""
        try:
            table = pq.read_table(parquet_path, columns=["equipment_id"])
        except Exception as exc:
            raise ValueError(
                f"读取 equipment_id 列失败：{parquet_path}: {exc}"
            ) from exc
        values = {
            str(value)
            for value in table.column("equipment_id").to_pylist()
            if value is not None
        }
        if not values:
            raise ValueError(f"产物缺少有效 equipment_id：{parquet_path}")
        if len(values) != 1:
            raise ValueError(
                "首版发布仅支持单设备产物，实际包含 "
                f"{len(values)} 个 equipment_id：{sorted(values)}"
            )
        return next(iter(values))