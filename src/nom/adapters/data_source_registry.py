"""数据源注册表与装配函数（C-ARCH-02/05）。

本层只允许被 ``nom.bootstrap`` 装配。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from nom.ports.clock import Clock
from nom.ports.data_source import DataSource
from nom.ports.idgen import IdGen
from nom.ports.platform import Platform

from nom.adapters.live_file import LiveFileDataSource
from nom.adapters.replay import ReplayDataSource
from nom.adapters.simulated import SimulatedDataSource

__all__ = [
    "DataSourceRegistry",
    "create_data_sources",
]


@dataclass(frozen=True, slots=True)
class DataSourceRegistry:
    """数据源注册表（不可变）。"""

    active: str
    sources: dict[str, DataSource] = field(default_factory=dict)

    def get(self) -> DataSource:
        """返回当前激活的数据源。"""
        source = self.sources.get(self.active)
        if source is None:
            raise RuntimeError(f"未找到激活的数据源: {self.active!r}")
        return source

    def get_source(self, kind: str) -> DataSource | None:
        """按类型获取数据源。"""
        return self.sources.get(kind)

    def list_available(self) -> tuple[str, ...]:
        """列出所有可用的数据源类型。"""
        return tuple(self.sources.keys())

    def switch(self, kind: str) -> DataSourceRegistry:
        """切换到指定数据源（返回新实例，不可变）。"""
        if kind not in self.sources:
            raise ValueError(f"未知数据源类型: {kind!r}")
        return DataSourceRegistry(active=kind, sources=self.sources)


def create_data_sources(
    platform: Platform,
    clock: Clock,
    idgen: IdGen,
    data_dir: Path,
    seed: int,
) -> DataSourceRegistry:
    """创建三个数据源实例并注册。

    Args:
        platform: 平台能力（用于路径处理）
        clock: 时钟端口
        idgen: 标识生成端口
        data_dir: 数据根目录
        seed: 仿真随机种子
    """
    simulated = SimulatedDataSource(
        clock=clock,
        idgen=idgen,
        scenarios=(),
        seed=seed,
    )
    replay = ReplayDataSource(
        base_dir=data_dir / "ts",
        clock=clock,
        idgen=idgen,
    )
    live_file = LiveFileDataSource(
        watch_dir=data_dir / "imports",
        clock=clock,
        idgen=idgen,
    )

    sources: dict[str, DataSource] = {
        "simulated": simulated,
        "replay": replay,
        "live_file": live_file,
    }
    return DataSourceRegistry(active="simulated", sources=sources)