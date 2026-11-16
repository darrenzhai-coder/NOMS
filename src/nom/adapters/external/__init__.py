"""外部只读数据源适配器族（F-DATA-05、ADR-0010、GB/T 46129 6.1.2.4）。

所有适配器实现 ``ports.DataSource`` 协议，只读：
- 只实现 ``query()`` / ``iter_batches()`` / ``is_available`` / ``close()``；
- 不写回外部系统；
- 连接失败 / 超时 / 越权统一抛 ``DataSourceError``，质量位记 ``bad``。

适配器配置在 ``config/sources.yaml`` 中，由 ``ExternalService`` 管理生命周期。
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from nom.ports.clock import Clock
from nom.ports.data_source import (
    DataSource,
    DataSourceError,
    TelemetryBatch,
)
from nom.ports.idgen import IdGen

__all__ = [
    "ExternalSourceConfig",
    "ExternalSourceError",
    "BaseExternalAdapter",
]

_LOGGER = logging.getLogger("nom.adapters.external")


class ExternalSourceError(DataSourceError):
    """外部数据源异常：连接失败 / 超时 / 越权 / 数据格式非法。"""

    def __init__(
        self,
        source: str,
        message: str,
        *,
        detail: object = None,
        category: str = "runtime",
    ) -> None:
        """
        Args:
            source: 数据源标识（如 ``dcs``、``third_party``、``file_drop``）
            message: 人类可读说明
            detail: 附加上下文（不暴露敏感数据）
            category: 异常分类 ``runtime``/``auth``/``format``/``config``
        """
        super().__init__(source, message, detail=detail)
        self.category = category


@dataclass(frozen=True, slots=True)
class ExternalSourceConfig:
    """单个外部数据源配置。

    字段对应 ``config/sources.yaml`` 中的条目。
    """

    name: str
    type: str
    endpoint: str
    #: 认证令牌（仅 token，不存密码）；null 表示无需认证。
    auth_token: str | None = None
    #: 白名单：允许访问的点位 / 端点 / 文件后缀
    whitelist: tuple[str, ...] = ()
    #: 轮询间隔（毫秒），0 表示事件驱动（如文件监控）
    poll_interval_ms: int = 5000
    #: 质量位回退值（连接失败时使用）
    quality_fallback: str = "bad"
    #: 超时（秒）
    timeout_seconds: float = 10.0
    #: 其他适配器专属配置
    options: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("ExternalSourceConfig.name 不能为空")
        if not self.type:
            raise ValueError("ExternalSourceConfig.type 不能为空")
        if not self.endpoint:
            raise ValueError("ExternalSourceConfig.endpoint 不能为空")
        if self.poll_interval_ms < 0:
            raise ValueError("ExternalSourceConfig.poll_interval_ms 不能为负")
        if self.timeout_seconds <= 0:
            raise ValueError("ExternalSourceConfig.timeout_seconds 必须为正数")


class BaseExternalAdapter(DataSource, ABC):
    """外部数据源适配器基类。

    子类必须实现 ``_do_query()`` 与 ``_check_available()``。
    基类提供白名单过滤、质量位回退、统一异常包装与审计日志。
    """

    __slots__ = ("_config", "_clock", "_idgen", "_logger")

    def __init__(
        self,
        config: ExternalSourceConfig,
        clock: Clock,
        idgen: IdGen,
    ) -> None:
        """
        Args:
            config: 数据源配置
            clock: 时钟端口（禁止业务代码直接 ``datetime.now()``）
            idgen: 标识生成端口
        """
        self._config = config
        self._clock = clock
        self._idgen = idgen
        self._logger = logging.getLogger(f"nom.adapters.external.{config.type}")

    @property
    def kind(self) -> str:
        return self._config.type

    @property
    def is_available(self) -> bool:
        try:
            return self._check_available()
        except ExternalSourceError:
            return False
        except Exception as exc:  # noqa: BLE001
            self._logger.warning("可用性检查异常：%s", exc)
            return False

    @abstractmethod
    def _check_available(self) -> bool:
        """子类实现：检查数据源是否可达。"""
        raise NotImplementedError

    def query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """查询数据，白名单过滤 + 异常统一包装。"""
        if not self.is_available:
            raise self._error(
                "数据源不可用",
                category="runtime",
                detail={"equipment_id": equipment_id},
            )
        try:
            batch = self._do_query(equipment_id, sensor_ids, start, end)
        except ExternalSourceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise self._error(
                f"查询失败：{exc}",
                category="runtime",
                detail={"equipment_id": equipment_id},
            ) from exc

        # 白名单过滤
        if self._config.whitelist:
            whitelist_set = set(self._config.whitelist)
            filtered = tuple(p for p in batch.points if p.sensor_id in whitelist_set)
            if len(filtered) != len(batch.points):
                self._logger.info(
                    "白名单过滤：%d → %d 点（%s）",
                    len(batch.points),
                    len(filtered),
                    self._config.name,
                )
            batch = TelemetryBatch(
                equipment_id=batch.equipment_id,
                window_start=batch.window_start,
                window_end=batch.window_end,
                points=filtered,
                quality_source=batch.quality_source,
            )

        # 质量位回退：空 batch 且质量位为 bad 时回退到 quality_fallback
        if not batch.points and batch.quality_source == "absent":
            fallback = self._config.quality_fallback
            if fallback in {"good", "suspect", "bad", "missing", "unknown"}:
                return TelemetryBatch(
                    equipment_id=equipment_id,
                    window_start=start,
                    window_end=end,
                    points=(),
                    quality_source="fallback",
                )

        return batch

    @abstractmethod
    def _do_query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """子类实现：实际数据读取。"""
        raise NotImplementedError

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
        """释放资源（默认无资源需释放）。"""
        pass

    def _error(
        self,
        message: str,
        *,
        category: str = "runtime",
        detail: object = None,
    ) -> ExternalSourceError:
        """构造带审计日志的异常。"""
        self._logger.error(
            "外部数据源异常：source=%s category=%s message=%s",
            self._config.name,
            category,
            message,
        )
        return ExternalSourceError(
            source=self._config.name,
            message=message,
            detail=detail,
            category=category,
        )
