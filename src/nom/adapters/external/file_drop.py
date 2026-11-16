"""文件拖放数据源适配器（F-DATA-05、ADR-0010）。

监控 ``data_dir/incoming/`` 目录，新增 Parquet/CSV 文件即触发读取。
实现策略：优先使用 ``watchdog`` 事件驱动；不可用时回退到轮询。

只读原则：读取后不删除/移动/改写源文件，由外部系统管理文件生命周期。
"""

from __future__ import annotations

import csv
import logging
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock, Thread
from time import sleep

from nom.adapters.external import (
    BaseExternalAdapter,
    ExternalSourceConfig,
    ExternalSourceError,
)
from nom.domain.quality import QUALITY_VALUES
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch
from nom.ports.idgen import IdGen

__all__ = ["FileDropAdapter"]

_LOGGER = logging.getLogger("nom.adapters.external.file_drop")

#: 支持的文件后缀（小写）
_SUPPORTED_EXTENSIONS = (".parquet", ".csv")

#: 轮询间隔（watchdog 不可用时回退）
_FALLBACK_POLL_SECONDS = 5.0


class FileDropAdapter(BaseExternalAdapter):
    """文件拖放数据源适配器。

    监控 ``incoming_dir`` 下新增的 Parquet/CSV 文件，按设备 ID 映射读取。
    文件命名约定：``<equipment_id>.<ext>`` 或 ``<equipment_id>_<metric>.<ext>``。
    """

    __slots__ = (
        "_incoming_dir",
        "_seen_files",
        "_lock",
        "_watchdog_available",
        "_polling_thread",
        "_stop_event",
        "_encoding",
    )

    def __init__(
        self,
        config: ExternalSourceConfig,
        clock: Clock,
        idgen: IdGen,
        *,
        encoding: str = "utf-8",
    ) -> None:
        super().__init__(config, clock, idgen)
        self._incoming_dir = Path(config.endpoint)
        self._encoding = encoding
        self._seen_files: set[Path] = set()
        self._lock = Lock()
        self._watchdog_available = False
        self._polling_thread: Thread | None = None
        self._stop_event: bool = False

        # 尝试启动 watchdog
        self._try_start_watchdog()

    def _try_start_watchdog(self) -> None:
        """尝试启动 watchdog 观察者；不可用则回退到轮询。"""
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except ImportError:
            _LOGGER.info("watchdog 不可用，回退到轮询模式（%s）", self._incoming_dir)
            self._start_polling()
            return

        class _Handler(FileSystemEventHandler):
            def __init__(self, adapter: FileDropAdapter) -> None:
                self._adapter = adapter

            def on_created(self, event) -> None:
                if event.is_directory:
                    return
                path = Path(event.src_path)
                if path.suffix.lower() in _SUPPORTED_EXTENSIONS:
                    _LOGGER.info("检测到新文件：%s", path.name)
                    with self._adapter._lock:
                        self._adapter._seen_files.add(path)

        try:
            self._observer = Observer()
            self._observer.schedule(_Handler(self), str(self._incoming_dir), recursive=False)
            self._observer.start()
            self._watchdog_available = True
            _LOGGER.info("文件监控已启动（watchdog）：%s", self._incoming_dir)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("watchdog 启动失败：%s，回退到轮询", exc)
            self._start_polling()

    def _start_polling(self) -> None:
        """启动后台轮询线程。"""

        def _poll() -> None:
            while not self._stop_event:
                try:
                    if self._incoming_dir.is_dir():
                        for path in self._incoming_dir.iterdir():
                            if path.suffix.lower() not in _SUPPORTED_EXTENSIONS:
                                continue
                            with self._lock:
                                if path not in self._seen_files:
                                    self._seen_files.add(path)
                                    _LOGGER.info("轮询发现新文件：%s", path.name)
                except Exception as exc:  # noqa: BLE001
                    _LOGGER.warning("轮询异常：%s", exc)
                sleep(_FALLBACK_POLL_SECONDS)

        self._polling_thread = Thread(target=_poll, daemon=True, name="file-drop-poll")
        self._polling_thread.start()

    def _check_available(self) -> bool:
        return self._incoming_dir.is_dir()

    def _do_query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """扫描 incoming 目录中匹配 equipment_id 的文件。"""
        if not self._incoming_dir.is_dir():
            raise self._error("监控目录不存在", detail=str(self._incoming_dir))

        sensor_filter = set(sensor_ids) if sensor_ids else None
        points: list[DataPoint] = []
        quality_source = "absent"

        # 扫描匹配文件：<equipment_id>.* 或 <equipment_id>_*
        prefix = f"{equipment_id}."
        prefix_underscore = f"{equipment_id}_"
        for path in self._incoming_dir.iterdir():
            if not path.is_file():
                continue
            ext = path.suffix.lower()
            if ext not in _SUPPORTED_EXTENSIONS:
                continue
            name = path.name
            if not (name.startswith(prefix) or name.startswith(prefix_underscore)):
                continue

            try:
                if ext == ".parquet":
                    points.extend(self._read_parquet(path, sensor_filter, start, end))
                    quality_source = "present"
                elif ext == ".csv":
                    points.extend(self._read_csv(path, sensor_filter, start, end))
            except ExternalSourceError:
                raise
            except Exception as exc:  # noqa: BLE001
                _LOGGER.warning("跳过文件 %s：%s", path.name, exc)

        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=tuple(sorted(points, key=lambda p: p.observed_at)),
            quality_source=quality_source,
        )

    def _read_csv(
        self,
        path: Path,
        sensor_filter: set[str] | None,
        start: datetime,
        end: datetime,
    ) -> list[DataPoint]:
        """读取 CSV 文件。"""
        points: list[DataPoint] = []
        try:
            with path.open(encoding=self._encoding) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    sensor_id = row.get("sensor_id", "")
                    if sensor_filter and sensor_id not in sensor_filter:
                        continue
                    try:
                        obs_str = row.get("observed_at", "")
                        obs_dt = datetime.fromisoformat(obs_str)
                    except ValueError:
                        continue
                    if obs_dt.tzinfo is None:
                        obs_dt = obs_dt.replace(tzinfo=UTC)
                    if obs_dt < start or obs_dt >= end:
                        continue
                    try:
                        value = float(row.get("value", "0"))
                    except ValueError:
                        continue
                    quality = row.get("quality", "unknown").strip().lower()
                    if quality not in QUALITY_VALUES:
                        quality = "unknown"
                    points.append(
                        DataPoint(
                            sensor_id=sensor_id,
                            metric=row.get("metric", ""),
                            observed_at=obs_dt,
                            value=value,
                            quality=quality,
                        )
                    )
        except OSError as exc:
            raise self._error(f"CSV 读取失败：{exc}", detail=str(path)) from exc
        return points

    def _read_parquet(
        self,
        path: Path,
        sensor_filter: set[str] | None,
        start: datetime,
        end: datetime,
    ) -> list[DataPoint]:
        """读取 Parquet 文件（DuckDB 可选依赖）。"""
        try:
            import duckdb
        except ImportError as exc:
            raise self._error(
                "Parquet 支持需要 DuckDB，但未安装",
                category="config",
                detail=str(path),
            ) from exc

        points: list[DataPoint] = []
        try:
            conn = duckdb.connect(database=":memory:")
            columns = conn.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]).fetchall()
            has_quality = any(str(c[0]) == "quality" for c in columns)
            conn.close()

            conn = duckdb.connect(database=":memory:")
            select_cols = "sensor_id, metric, observed_at, value"
            if has_quality:
                select_cols += ", quality"
            query = f"""
                SELECT {select_cols}
                FROM read_parquet(?)
                WHERE observed_at >= ? AND observed_at < ?
                ORDER BY observed_at ASC
            """
            rows = conn.execute(query, [str(path), start.isoformat(), end.isoformat()]).fetchall()
            conn.close()

            for row in rows:
                sensor_id = str(row[0])
                if sensor_filter and sensor_id not in sensor_filter:
                    continue
                if has_quality:
                    _, metric, observed_at, value, quality = row
                else:
                    _, metric, observed_at, value = row
                    quality = "unknown"
                if isinstance(observed_at, str):
                    obs_dt = datetime.fromisoformat(observed_at)
                else:
                    obs_dt = observed_at
                if obs_dt.tzinfo is None:
                    obs_dt = obs_dt.replace(tzinfo=UTC)
                points.append(
                    DataPoint(
                        sensor_id=sensor_id,
                        metric=str(metric),
                        observed_at=obs_dt,
                        value=float(value),
                        quality=self._normalize_quality(quality),
                    )
                )
        except Exception as exc:
            raise self._error(f"Parquet 读取失败：{exc}", detail=str(path)) from exc
        return points

    @staticmethod
    def _normalize_quality(value: object) -> str:
        """归一化质量位，非法取值落 ``unknown``。"""
        text = "" if value is None else str(value).strip().lower()
        if text in QUALITY_VALUES:
            return text
        return "unknown"

    def close(self) -> None:
        """停止监控线程。"""
        self._stop_event = True
        if self._polling_thread is not None and self._polling_thread.is_alive():
            self._polling_thread.join(timeout=3.0)
