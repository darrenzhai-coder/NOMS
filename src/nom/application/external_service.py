"""外部数据源服务层（F-DATA-05）。

管理外部只读数据源适配器的生命周期：加载配置、创建实例、启动/停止、
连接测试。所有适配器只读，不写回外部系统。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from nom.adapters.external import (
    BaseExternalAdapter,
    ExternalSourceConfig,
    ExternalSourceError,
)
from nom.adapters.external.dcs import DcsAdapter
from nom.adapters.external.file_drop import FileDropAdapter
from nom.adapters.external.rest import ThirdPartyAdapter
from nom.application.config import ExternalSourcesConfig
from nom.ports.clock import Clock
from nom.ports.data_source import DataSourceError, TelemetryBatch
from nom.ports.idgen import IdGen

__all__ = [
    "ExternalService",
    "ExternalServiceError",
    "SourceStatus",
]

_LOGGER = logging.getLogger("nom.application.external")


class ExternalServiceError(Exception):
    """外部数据源服务异常。"""

    def __init__(self, source: str, message: str, *, detail: object = None) -> None:
        self.source = source
        self.message = message
        self.detail = detail
        super().__init__(f"[{source}] {message}")


@dataclass(frozen=True, slots=True)
class SourceStatus:
    """外部数据源状态。"""

    name: str
    type: str
    endpoint: str
    available: bool
    quality_fallback: str
    poll_interval_ms: int
    whitelist_count: int
    error: str | None = None


@dataclass
class ExternalService:
    """外部数据源服务。

    管理所有外部只读数据源适配器的生命周期。
    适配器的创建与销毁都通过本服务，禁止业务代码直接实例化适配器。
    """

    _config: ExternalSourcesConfig
    _clock: Clock
    _idgen: IdGen
    _adapters: dict[str, BaseExternalAdapter] = field(default_factory=dict, init=False)
    _started: bool = field(default=False, init=False)

    def start_all(self) -> None:
        """启动所有已配置的外部数据源适配器。"""
        if self._started:
            _LOGGER.warning("外部数据源服务已启动，跳过重复调用")
            return

        if not self._config.sources:
            _LOGGER.info("未配置外部数据源，跳过启动")
            self._started = True
            return

        for src_cfg in self._config.sources:
            try:
                adapter = self._create_adapter(src_cfg)
                self._adapters[src_cfg.name] = adapter
                _LOGGER.info(
                    "外部数据源已加载：name=%s type=%s endpoint=%s",
                    src_cfg.name,
                    src_cfg.type,
                    src_cfg.endpoint,
                )
            except Exception as exc:  # noqa: BLE001
                _LOGGER.error("外部数据源加载失败：name=%s error=%s", src_cfg.name, exc)

        self._started = True
        _LOGGER.info("外部数据源服务已启动：%d 个源", len(self._adapters))

    def stop_all(self) -> None:
        """停止所有适配器。"""
        for name, adapter in self._adapters.items():
            try:
                adapter.close()
            except Exception as exc:  # noqa: BLE001
                _LOGGER.warning("关闭适配器 %s 时异常：%s", name, exc)
        self._adapters.clear()
        self._started = False
        _LOGGER.info("外部数据源服务已停止")

    def get_adapter(self, name: str) -> BaseExternalAdapter | None:
        """按名称获取适配器。"""
        return self._adapters.get(name)

    def query(
        self,
        name: str,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """向指定数据源查询数据。"""
        adapter = self._adapters.get(name)
        if adapter is None:
            raise ExternalServiceError(
                name, f"未找到数据源：{name}", detail={"available": list(self._adapters.keys())}
            )
        try:
            return adapter.query(equipment_id, sensor_ids, start, end)
        except DataSourceError as exc:
            raise ExternalServiceError(name, str(exc), detail=exc.detail) from exc

    def _create_adapter(self, cfg: ExternalSourceConfig) -> BaseExternalAdapter:
        """按 type 创建适配器实例。"""
        if cfg.type == "dcs":
            return DcsAdapter(config=cfg, clock=self._clock, idgen=self._idgen)
        if cfg.type == "third_party":
            return ThirdPartyAdapter(config=cfg, clock=self._clock, idgen=self._idgen)
        if cfg.type == "file_drop":
            return FileDropAdapter(config=cfg, clock=self._clock, idgen=self._idgen)
        raise ValueError(f"未知外部数据源类型：{cfg.type!r}")

    def list_sources(self) -> list[SourceStatus]:
        """返回所有数据源的状态。"""
        statuses: list[SourceStatus] = []
        for src_cfg in self._config.sources:
            adapter = self._adapters.get(src_cfg.name)
            if adapter is not None:
                statuses.append(
                    SourceStatus(
                        name=src_cfg.name,
                        type=src_cfg.type,
                        endpoint=src_cfg.endpoint,
                        available=adapter.is_available,
                        quality_fallback=src_cfg.quality_fallback,
                        poll_interval_ms=src_cfg.poll_interval_ms,
                        whitelist_count=len(src_cfg.whitelist),
                    )
                )
            else:
                statuses.append(
                    SourceStatus(
                        name=src_cfg.name,
                        type=src_cfg.type,
                        endpoint=src_cfg.endpoint,
                        available=False,
                        quality_fallback=src_cfg.quality_fallback,
                        poll_interval_ms=src_cfg.poll_interval_ms,
                        whitelist_count=len(src_cfg.whitelist),
                        error="适配器未加载",
                    )
                )
        return statuses

    def test_connection(self, name: str) -> tuple[bool, str]:
        """测试指定数据源的连接。"""
        adapter = self._adapters.get(name)
        if adapter is None:
            return False, f"未找到数据源：{name}"
        try:
            available = adapter.is_available
            return available, "ok" if available else "数据源不可达"
        except ExternalSourceError as exc:
            return False, str(exc)
        except Exception as exc:  # noqa: BLE001
            return False, f"连接测试异常：{exc}"

    def __enter__(self) -> ExternalService:
        self.start_all()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.stop_all()
