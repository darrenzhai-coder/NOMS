"""回放数据源适配器（F-DATA-01、ADR-0007 §2）。

从 Parquet 文件按时间区间读取历史遥测数据。

读取契约：

- 先探测列：有 ``quality`` 列则原值透传，无则回填 ``unknown`` 并标记
  ``quality_source="absent"``，禁止把缺失质量位当成 ``good``；
- 同目录存在 ``schema.json`` 时校验 MAJOR，高于程序支持则抛
  ``DataSourceError``，不静默降级；
- DuckDB 为可选依赖，不可用时 ``is_available=False``。
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from nom.domain.quality import QUALITY_VALUES, QualityGrade
from nom.ports.clock import Clock
from nom.ports.data_source import (
    DataPoint,
    DataSource,
    DataSourceError,
    DataSourceKind,
    TelemetryBatch,
)
from nom.ports.idgen import IdGen

__all__ = ["ReplayDataSource"]

#: 本程序支持的 Parquet schema 主版本（ADR-0007 §1）。
_SUPPORTED_SCHEMA_MAJOR = 1

# DuckDB 为可选依赖
try:
    import duckdb

    _DUCKDB_AVAILABLE = True
except ImportError:
    _DUCKDB_AVAILABLE = False


def _normalize_quality(value: object) -> str:
    """归一化质量位。

    - 五值原样透传；
    - ADR-0007 前的旧三值 ``degraded`` 映射为 ``suspect``；
    - 空值或无法识别的取值落 ``unknown``，绝不当作 ``good``。
    """
    text = "" if value is None else str(value).strip().lower()
    if text == "degraded":
        return QualityGrade.SUSPECT.value
    if text in QUALITY_VALUES:
        return text
    return QualityGrade.UNKNOWN.value


class ReplayDataSource(DataSource):
    """回放数据源。

    从 ``base_dir / f"{equipment_id}.parquet"`` 读取，
    用 DuckDB 按时间区间过滤。
    """

    __slots__ = ("_base_dir", "_clock", "_idgen", "_conn")

    def __init__(
        self,
        base_dir: Path,
        clock: Clock,
        idgen: IdGen,
    ) -> None:
        self._base_dir = base_dir
        self._clock = clock
        self._idgen = idgen
        self._conn = None
        if _DUCKDB_AVAILABLE:
            try:
                # 内存库不支持 read_only=True，否则连接恒为 None、查询恒空。
                self._conn = duckdb.connect(database=":memory:")
            except Exception:
                self._conn = None

    @property
    def kind(self) -> str:
        return DataSourceKind.REPLAY

    @property
    def is_available(self) -> bool:
        return _DUCKDB_AVAILABLE and self._base_dir.is_dir()

    def _check_schema_version(self, file_path: Path) -> None:
        """校验同目录 ``schema.json`` 的 MAJOR，不兼容直接失败。"""
        schema_path = file_path.parent / "schema.json"
        if not schema_path.is_file():
            # 旧数据集可能没有 schema.json，按兼容读取，质量位缺失时落 unknown。
            return
        try:
            payload = json.loads(schema_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DataSourceError(
                source="replay",
                message=f"schema.json 无法解析: {exc}",
                detail={"file": str(schema_path)},
            ) from exc
        version = payload.get("schema_version") if isinstance(payload, dict) else None
        if not version:
            raise DataSourceError(
                source="replay",
                message="schema.json 缺少 schema_version",
                detail={"file": str(schema_path)},
            )
        try:
            major = int(str(version).split(".", 1)[0])
        except ValueError as exc:
            raise DataSourceError(
                source="replay",
                message=f"schema_version 非法: {version!r}",
                detail={"file": str(schema_path)},
            ) from exc
        if major > _SUPPORTED_SCHEMA_MAJOR:
            raise DataSourceError(
                source="replay",
                message=(
                    f"schema_version {version} 高于程序支持的主版本 "
                    f"{_SUPPORTED_SCHEMA_MAJOR}，拒绝读取"
                ),
                detail={"file": str(schema_path)},
            )

    def _describe_columns(self, file_path: Path) -> tuple[str, ...]:
        """返回 Parquet 列名（DuckDB DESCRIBE）。"""
        if self._conn is None:
            raise DataSourceError(
                source="replay",
                message="DuckDB 连接不可用",
            )
        try:
            rows = self._conn.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)",
                [str(file_path)],
            ).fetchall()
        except Exception as exc:
            raise DataSourceError(
                source="replay",
                message=f"列探测失败: {exc}",
                detail={"file": str(file_path)},
            ) from exc
        return tuple(str(row[0]) for row in rows)

    def query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """查询指定设备、测点、时间区间的遥测数据。

        如果文件不存在，返回空 batch。
        """
        if not self.is_available:
            raise DataSourceError(
                source="replay",
                message="数据源不可用（DuckDB 不可用或 base_dir 不存在）",
            )
        file_path = self._base_dir / f"{equipment_id}.parquet"
        if not file_path.is_file():
            return TelemetryBatch(
                equipment_id=equipment_id,
                window_start=start,
                window_end=end,
                points=(),
            )

        if self._conn is None:
            return TelemetryBatch(
                equipment_id=equipment_id,
                window_start=start,
                window_end=end,
                points=(),
            )

        self._check_schema_version(file_path)
        columns = self._describe_columns(file_path)
        has_quality = "quality" in columns
        quality_source = "present" if has_quality else "absent"

        select_columns = ["sensor_id", "metric", "observed_at", "value"]
        if has_quality:
            select_columns.append("quality")

        start_str = start.isoformat()
        end_str = end.isoformat()

        query = f"""
            SELECT {", ".join(select_columns)}
            FROM read_parquet(?)
            WHERE observed_at >= ? AND observed_at < ?
        """
        params: list[str | float] = [str(file_path), start_str, end_str]

        if sensor_ids:
            placeholders = ",".join("?" for _ in sensor_ids)
            query += f" AND sensor_id IN ({placeholders})"
            params.extend(sensor_ids)

        query += " ORDER BY observed_at ASC"

        try:
            result = self._conn.execute(query, params).fetchall()
        except Exception as exc:
            raise DataSourceError(
                source="replay",
                message=f"查询失败: {exc}",
                detail={"equipment_id": equipment_id},
            ) from exc

        points: list[DataPoint] = []
        for row in result:
            if has_quality:
                sensor_id, metric, observed_at, value, quality = row
            else:
                sensor_id, metric, observed_at, value = row
                quality = QualityGrade.UNKNOWN.value
            if isinstance(observed_at, str):
                obs_dt = datetime.fromisoformat(observed_at)
            else:
                obs_dt = observed_at
            points.append(
                DataPoint(
                    sensor_id=str(sensor_id),
                    metric=str(metric),
                    observed_at=obs_dt,
                    value=float(value),
                    quality=_normalize_quality(quality),
                )
            )

        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=tuple(points),
            quality_source=quality_source,
        )

    def iter_batches(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
        window_seconds: int = 3600,
    ) -> Iterator[TelemetryBatch]:
        """按窗口迭代查询。"""
        current = start.timestamp()
        end_ts = end.timestamp()
        while current < end_ts:
            window_end_ts = min(current + window_seconds, end_ts)
            batch = self.query(
                equipment_id,
                sensor_ids,
                datetime.fromtimestamp(current),
                datetime.fromtimestamp(window_end_ts),
            )
            if batch.points:
                yield batch
            current = window_end_ts

    def close(self) -> None:
        """释放 DuckDB 连接。"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
