"""第三方 REST API 只读数据源适配器（F-DATA-05、ADR-0010）。

只读接入白名单端点，支持 JSON/Parquet 响应。
使用 httpx 异步客户端，由 ``ExternalService`` 管理生命周期。
"""

from __future__ import annotations

import csv
import io
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nom.adapters.external import (
    BaseExternalAdapter,
    ExternalSourceConfig,
    ExternalSourceError,
)
from nom.domain.quality import QUALITY_VALUES
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch
from nom.ports.idgen import IdGen

__all__ = ["ThirdPartyAdapter"]

_LOGGER = logging.getLogger("nom.adapters.external.rest")


class ThirdPartyAdapter(BaseExternalAdapter):
    """第三方 REST API 只读接入适配器。

    配置示例::

        type: third_party
        endpoint: https://api.example.com/v1/
        auth_token: "bearer xxx"
        whitelist:
          - sensors/temp_001
          - sensors/pressure_*
        poll_interval_ms: 10000
        timeout_seconds: 15.0
        options:
          response_format: json  # json | parquet
          time_range_param: "range"

    查询时 ``equipment_id`` 映射为 API 路径 ``/equipment/{equipment_id}/data``。
    """

    __slots__ = (
        "_base_url",
        "_client",
        "_format",
        "_time_range_param",
        "_closed",
    )

    def __init__(
        self,
        config: ExternalSourceConfig,
        clock: Clock,
        idgen: IdGen,
    ) -> None:
        super().__init__(config, clock, idgen)
        self._base_url = config.endpoint.rstrip("/") + "/"
        self._closed = False
        self._format = str(config.options.get("response_format", "json")).lower()
        if self._format not in {"json", "parquet", "csv"}:
            raise ValueError(f"不支持的响应格式：{self._format!r}")
        self._time_range_param = str(config.options.get("time_range_param", "range"))

        # 延迟创建 httpx 客户端（避免启动时连接）
        self._client: Any = None

    def _get_client(self):
        """懒初始化 httpx 客户端。"""
        if self._client is not None:
            return self._client
        import httpx

        headers = {"Accept": "application/json"}
        if self._config.auth_token:
            headers["Authorization"] = f"Bearer {self._config.auth_token}"
        timeout = httpx.Timeout(self._config.timeout_seconds, connect=5.0)
        self._client = httpx.Client(
            base_url=self._base_url,
            headers=headers,
            timeout=timeout,
            follow_redirects=True,
        )
        return self._client

    def _check_available(self) -> bool:
        try:
            client = self._get_client()
            # 轻量 HEAD/GET 探测
            resp = client.get("health", follow_redirects=True)
            return resp.is_success or resp.status_code in (404, 405)
        except Exception as exc:  # noqa: BLE001
            _LOGGER.debug("第三方数据源不可达：%s", exc)
            return False

    def _do_query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """调用 REST API 获取数据。"""
        if self._closed:
            raise self._error("适配器已关闭", category="runtime")

        client = self._get_client()
        # 白名单检查
        if self._config.whitelist and (
            equipment_id not in self._config.whitelist
            and not any(self._match_pattern(equipment_id, pat) for pat in self._config.whitelist)
        ):
            raise self._error(
                "设备不在白名单中",
                category="auth",
                detail={"equipment_id": equipment_id},
            )

        params: dict[str, Any] = {
            self._time_range_param: f"{start.isoformat()}/{end.isoformat()}",
        }
        if sensor_ids:
            params["sensors"] = ",".join(sensor_ids)

        try:
            resp = client.get(f"equipment/{equipment_id}/data", params=params)
        except Exception as exc:
            raise self._error(
                f"HTTP 请求失败：{exc}",
                category="runtime",
                detail={"equipment_id": equipment_id},
            ) from exc

        if resp.status_code == 401:
            raise self._error(
                "认证失败（401）",
                category="auth",
                detail={"equipment_id": equipment_id},
            )
        if resp.status_code == 403:
            raise self._error(
                "越权访问（403）",
                category="auth",
                detail={"equipment_id": equipment_id},
            )
        if resp.status_code == 404:
            _LOGGER.info("设备数据不存在：%s", equipment_id)
            return TelemetryBatch(
                equipment_id=equipment_id,
                window_start=start,
                window_end=end,
                points=(),
                quality_source="absent",
            )
        if not resp.is_success:
            raise self._error(
                f"HTTP {resp.status_code}",
                category="runtime",
                detail={"equipment_id": equipment_id, "status": resp.status_code},
            )

        points = self._parse_response(resp, equipment_id, start, end)
        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=tuple(sorted(points, key=lambda p: p.observed_at)),
            quality_source="present",
        )

    def _parse_response(
        self,
        resp: Any,
        equipment_id: str,
        start: datetime,
        end: datetime,
    ) -> list[DataPoint]:
        """按响应格式解析数据。"""
        if self._format == "json":
            return self._parse_json(resp, equipment_id, start, end)
        if self._format == "csv":
            return self._parse_csv(resp, equipment_id, start, end)
        # parquet
        return self._parse_parquet(resp, equipment_id, start, end)

    @staticmethod
    def _parse_json(
        resp: Any, equipment_id: str, start: datetime, end: datetime
    ) -> list[DataPoint]:
        """JSON 响应解析：支持 {points: [...]} 或 [...] 两种结构。"""
        try:
            data = resp.json()
        except json.JSONDecodeError as exc:
            raise ExternalSourceError(
                "third_party", f"JSON 解析失败：{exc}", category="format"
            ) from exc

        if isinstance(data, dict) and "points" in data:
            items = data["points"]
        elif isinstance(data, list):
            items = data
        else:
            raise ExternalSourceError(
                "third_party",
                "响应结构非法：期望 {points: [...]} 或 [...]",
                category="format",
            )

        points: list[DataPoint] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            sensor_id = str(item.get("sensor_id", ""))
            metric = str(item.get("metric", ""))
            try:
                obs_str = str(item.get("observed_at", ""))
                obs_dt = datetime.fromisoformat(obs_str.replace("Z", "+00:00"))
            except (ValueError, TypeError):
                continue
            if obs_dt.tzinfo is None:
                obs_dt = obs_dt.replace(tzinfo=UTC)
            if obs_dt < start or obs_dt >= end:
                continue
            try:
                value = float(item.get("value", 0))
            except (ValueError, TypeError):
                continue
            quality = str(item.get("quality", "unknown")).strip().lower()
            if quality not in QUALITY_VALUES:
                quality = "unknown"
            points.append(
                DataPoint(
                    sensor_id=sensor_id,
                    metric=metric,
                    observed_at=obs_dt,
                    value=value,
                    quality=quality,
                )
            )
        return points

    @staticmethod
    def _parse_csv(resp: Any, equipment_id: str, start: datetime, end: datetime) -> list[DataPoint]:
        """CSV 响应解析。"""
        points: list[DataPoint] = []
        try:
            reader = csv.DictReader(io.StringIO(resp.text))
            for row in reader:
                sensor_id = row.get("sensor_id", "")
                try:
                    obs_str = row.get("observed_at", "")
                    obs_dt = datetime.fromisoformat(obs_str.replace("Z", "+00:00"))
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
        except Exception as exc:
            raise ExternalSourceError(
                "third_party", f"CSV 解析失败：{exc}", category="format"
            ) from exc
        return points

    def _parse_parquet(
        self,
        resp: Any,
        equipment_id: str,
        start: datetime,
        end: datetime,
    ) -> list[DataPoint]:
        """Parquet 响应解析（写入临时文件后 DuckDB 读取）。"""
        try:
            import duckdb
        except ImportError as exc:
            raise self._error(
                "Parquet 支持需要 DuckDB",
                category="config",
            ) from exc

        tmp_path = Path(self._config.options.get("tmp_dir", ".")) / f"_{equipment_id}_tmp.parquet"
        try:
            tmp_path.write_bytes(resp.content)
            conn = duckdb.connect(database=":memory:")
            rows = conn.execute(
                """
                SELECT sensor_id, metric, observed_at, value, quality
                FROM read_parquet(?)
                WHERE observed_at >= ? AND observed_at < ?
                ORDER BY observed_at ASC
                """,
                [str(tmp_path), start.isoformat(), end.isoformat()],
            ).fetchall()
            conn.close()
            points: list[DataPoint] = []
            for row in rows:
                sensor_id, metric, observed_at, value, quality = row
                if isinstance(observed_at, str):
                    obs_dt = datetime.fromisoformat(observed_at)
                else:
                    obs_dt = observed_at
                if obs_dt.tzinfo is None:
                    obs_dt = obs_dt.replace(tzinfo=UTC)
                points.append(
                    DataPoint(
                        sensor_id=str(sensor_id),
                        metric=str(metric),
                        observed_at=obs_dt,
                        value=float(value),
                        quality=self._normalize_quality(quality),
                    )
                )
            return points
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def _normalize_quality(value: object) -> str:
        text = "" if value is None else str(value).strip().lower()
        return text if text in QUALITY_VALUES else "unknown"

    @staticmethod
    def _match_pattern(value: str, pattern: str) -> bool:
        """简单的通配符匹配（仅支持尾部 *）。"""
        if pattern.endswith("*"):
            return value.startswith(pattern[:-1])
        return False

    def close(self) -> None:
        """关闭 HTTP 客户端。"""
        self._closed = True
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None
