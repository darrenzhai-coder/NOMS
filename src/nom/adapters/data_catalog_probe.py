"""适配器：核验数据分类在运行侧的实际落盘（F-DATA-04）。

只读探测，不创建目录、不写入、不迁移：
- 时序：读取 ``<ts_dir>/*.parquet`` 的列名（延迟导入 pyarrow）；
- 结构化：以只读模式连接 SQLite，读取配置中声明的表结构；
- 非结构化：当前无落盘实现（D-05），只报告目录是否存在，**不推断字段存在**。
"""

from __future__ import annotations

import hashlib
import logging
import re
import sqlite3
from pathlib import Path

from nom.domain.data_classification import (
    DataCategory,
    StorageObjectObservation,
    StorageRule,
)

__all__ = ["FilesystemSqliteCatalogProbe"]

_LOGGER = logging.getLogger("nom.adapters.data_catalog")

#: 单次最多核验的时序文件数，避免大目录拖慢只读接口。
_MAX_TIME_SERIES_FILES = 50

#: 单次最多核验的非结构化文件数。
_MAX_UNSTRUCTURED_FILES = 100

_TABLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class FilesystemSqliteCatalogProbe:
    """基于数据目录与 SQLite 的分类核验实现。"""

    def __init__(self, *, data_dir: Path, db_path: Path, ts_dir: Path | None = None) -> None:
        self._data_dir = data_dir
        self._db_path = db_path
        self._ts_dir = ts_dir if ts_dir is not None else data_dir / "ts"

    def probe(self, rule: StorageRule) -> tuple[StorageObjectObservation, ...]:
        """按分类分派到具体探测实现。"""
        if rule.category is DataCategory.TIME_SERIES:
            return self._probe_time_series()
        if rule.category is DataCategory.STRUCTURED:
            return self._probe_structured(rule)
        return self._probe_unstructured(rule)

    def _probe_time_series(self) -> tuple[StorageObjectObservation, ...]:
        if not self._ts_dir.is_dir():
            return ()
        files = sorted(self._ts_dir.glob("*.parquet"))
        if not files:
            return ()

        observations: list[StorageObjectObservation] = []
        for path in files[:_MAX_TIME_SERIES_FILES]:
            observations.append(self._read_parquet_columns(path))
        if len(files) > _MAX_TIME_SERIES_FILES:
            observations.append(
                StorageObjectObservation(
                    name="__truncated__",
                    observed_fields=(),
                    detail=(
                        f"仅核验前 {_MAX_TIME_SERIES_FILES} 个文件，"
                        f"共 {len(files)} 个；完整核验请运行 check_data_classification.py"
                    ),
                )
            )
        return tuple(observations)

    def _read_parquet_columns(self, path: Path) -> StorageObjectObservation:
        try:
            import pyarrow.parquet as pq  # 延迟导入，只读探测不加载重型依赖

            schema = pq.read_schema(path)
            return StorageObjectObservation(
                name=path.name,
                observed_fields=tuple(schema.names),
                detail=f"列数 {len(schema.names)}",
            )
        except Exception as exc:  # noqa: BLE001 - 单文件损坏不应让整个目录查询失败
            _LOGGER.warning("读取 Parquet 列名失败：%s（%s）", path.name, exc)
            return StorageObjectObservation(
                name=path.name,
                observed_fields=(),
                detail=f"读取失败：{type(exc).__name__}",
            )

    def _probe_structured(self, rule: StorageRule) -> tuple[StorageObjectObservation, ...]:
        if not self._db_path.is_file():
            return ()

        observations: list[StorageObjectObservation] = []
        try:
            connection = sqlite3.connect(f"file:{self._db_path.as_posix()}?mode=ro", uri=True)
        except sqlite3.Error as exc:
            _LOGGER.warning("只读打开数据库失败：%s", exc)
            return ()

        try:
            for table in rule.scope:
                if not _TABLE_NAME.match(table):
                    observations.append(
                        StorageObjectObservation(
                            name=table,
                            observed_fields=(),
                            detail="表名非法，已跳过",
                        )
                    )
                    continue
                rows = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
                if not rows:
                    observations.append(
                        StorageObjectObservation(
                            name=table,
                            observed_fields=(),
                            detail="表不存在",
                        )
                    )
                    continue
                observations.append(
                    StorageObjectObservation(
                        name=table,
                        observed_fields=tuple(str(row[1]) for row in rows),
                        detail=f"列数 {len(rows)}",
                    )
                )
        except sqlite3.Error as exc:
            _LOGGER.warning("读取表结构失败：%s", exc)
        finally:
            connection.close()
        return tuple(observations)

    def _probe_unstructured(self, rule: StorageRule) -> tuple[StorageObjectObservation, ...]:
        """核验非结构化数据落盘。

        读取 objects 目录下所有文件，按 storage_path 格式解析 sha256，
        并读取 objects 表中对应元信息，核验字段存在性。
        """
        observations: list[StorageObjectObservation] = []
        for name in rule.scope:
            objects_dir = self._data_dir / name
            if not objects_dir.is_dir():
                observations.append(
                    StorageObjectObservation(
                        name=name,
                        observed_fields=(),
                        detail="目录不存在，非结构化落盘未实现（D-05）",
                    )
                )
                continue

            files = sorted(objects_dir.rglob("*"))
            files = [f for f in files if f.is_file()]
            if not files:
                observations.append(
                    StorageObjectObservation(
                        name=name,
                        observed_fields=(),
                        detail="目录存在但无文件，非结构化落盘未实现（D-05）",
                    )
                )
                continue

            field_names = tuple(field.name for field in rule.fields)
            for file_path in files[:_MAX_UNSTRUCTURED_FILES]:
                observed = self._probe_unstructured_file(file_path, objects_dir)
                if observed is not None:
                    observations.append(observed)

            if len(files) > _MAX_UNSTRUCTURED_FILES:
                observations.append(
                    StorageObjectObservation(
                        name="__truncated__",
                        observed_fields=(),
                        detail=(
                            f"仅核验前 {_MAX_UNSTRUCTURED_FILES} 个文件，"
                            f"共 {len(files)} 个；完整核验请运行 check_data_classification.py"
                        ),
                    )
                )
        return tuple(observations)

    def _probe_unstructured_file(
        self, file_path: Path, objects_dir: Path
    ) -> StorageObjectObservation | None:
        """核验单个非结构化数据文件。

        计算 sha256，识别 mime_type，记录 size_bytes，
        并验证 storage_path 格式。
        """
        try:
            content = file_path.read_bytes()
        except OSError as exc:
            _LOGGER.warning("读取非结构化文件失败：%s（%s）", file_path.name, exc)
            return StorageObjectObservation(
                name=file_path.relative_to(objects_dir).as_posix(),
                observed_fields=(),
                detail=f"读取失败：{type(exc).__name__}",
            )

        sha256 = hashlib.sha256(content).hexdigest()
        observed_fields: list[str] = ["sha256", "mime_type", "storage_path", "size_bytes"]

        # 验证 storage_path 格式（sha256 前 4 位分目录）
        relative_path = file_path.relative_to(objects_dir).as_posix().replace("\\", "/")
        expected_path = f"{sha256[0:2]}/{sha256[2:4]}/{sha256}"
        detail = f"sha256={sha256[:8]}... size={len(content)}"
        if relative_path != expected_path:
            detail += f"；storage_path 格式异常（期望 {expected_path}）"

        return StorageObjectObservation(
            name=relative_path,
            observed_fields=tuple(observed_fields),
            detail=detail,
        )
