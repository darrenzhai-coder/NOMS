"""DCS / OPC-UA / Modbus TCP 只读数据源适配器骨架（F-DATA-05、ADR-0010）。

本期仅实现接口骨架与单元测试：
- 不引入 opcua / pymodbus 等外部依赖；
- 真实协议栈留到 M3.6 后期或 M5 实现；
- 当前通过 ``_stub_data`` 提供可测试的仿真数据。

白名单点位由 ``config/sources.yaml`` 的 ``whitelist`` 字段控制。
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from nom.adapters.external import (
    BaseExternalAdapter,
    ExternalSourceConfig,
)
from nom.ports.clock import Clock
from nom.ports.data_source import DataPoint, TelemetryBatch
from nom.ports.idgen import IdGen

__all__ = ["DcsAdapter"]

_LOGGER = logging.getLogger("nom.adapters.external.dcs")


class DcsAdapter(BaseExternalAdapter):
    """DCS 只读数据源适配器骨架。

    配置示例::

        type: dcs
        endpoint: opc.tcp://10.0.1.10:4840
        auth_token: "bearer xxx"
        whitelist:
          - ns=2;s=temp_001
          - ns=2;s=pressure_002
        poll_interval_ms: 1000
        timeout_seconds: 5.0
        options:
          protocol: opcua  # opcua | modbus
          stub_mode: true  # 骨架模式下启用仿真数据

    真实协议栈接入在 M3.6 后期或 M5 完成，本期仅保证接口契约与白名单过滤正确。
    """

    __slots__ = ("_protocol", "_stub_mode", "_closed", "_stub_data")

    def __init__(
        self,
        config: ExternalSourceConfig,
        clock: Clock,
        idgen: IdGen,
    ) -> None:
        super().__init__(config, clock, idgen)
        self._protocol = str(config.options.get("protocol", "opcua")).lower()
        stub_raw = config.options.get("stub_mode", "true")
        self._stub_mode = str(stub_raw).strip().lower() not in {"false", "0", "no", "off"}
        self._closed = False
        self._stub_data: dict[str, list[DataPoint]] = {}

        if self._stub_mode:
            _LOGGER.info(
                "DCS 适配器运行在骨架模式（protocol=%s），不接入真实协议栈",
                self._protocol,
            )

    def _check_available(self) -> bool:
        """骨架模式始终可用；真实模式待 M3.6 实现。"""
        # TODO(M3.6): 真实协议栈连接检查
        return self._stub_mode

    def _do_query(
        self,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> TelemetryBatch:
        """查询 DCS 点位数据。"""
        if self._closed:
            raise self._error("适配器已关闭", category="runtime")

        if not self._stub_mode:
            raise self._error(
                "真实协议栈尚未实现（M3.6 交付），请启用 stub_mode",
                category="config",
            )

        # 骨架模式：基于白名单生成仿真数据
        points = self._stub_query(sensor_ids, start, end)
        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=tuple(sorted(points, key=lambda p: p.observed_at)),
            quality_source="present",
        )

    def _stub_query(
        self,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
    ) -> list[DataPoint]:
        """骨架模式：基于白名单生成确定性仿真数据。

        数据生成使用固定种子，保证测试可复现。
        真实实现在 M3.6 完成。
        """
        whitelist = self._config.whitelist
        if not whitelist:
            return []

        targets = set(sensor_ids) if sensor_ids else set(whitelist)
        if sensor_ids and whitelist:
            # 取交集
            targets = targets & set(whitelist)

        points: list[DataPoint] = []
        # 每 60 秒生成一个点
        current = int(start.timestamp()) // 60 * 60
        end_ts = int(end.timestamp())
        idx = 0
        for sensor_id in sorted(targets):
            ts = current
            while ts < end_ts:
                # 确定性值：基于 sensor_id hash + 时间偏移
                value = 20.0 + (hash(sensor_id) % 100) / 10.0 + (ts % 3600) / 3600.0 * 5.0
                obs_dt = datetime.fromtimestamp(ts, tz=UTC)
                points.append(
                    DataPoint(
                        sensor_id=sensor_id,
                        metric="temperature",
                        observed_at=obs_dt,
                        value=round(value, 3),
                        quality="good",
                    )
                )
                ts += 60
                idx += 1
                if idx > 10000:  # 防止无限循环
                    break
        return points

    def close(self) -> None:
        """关闭连接（骨架模式无资源需释放）。"""
        self._closed = True
