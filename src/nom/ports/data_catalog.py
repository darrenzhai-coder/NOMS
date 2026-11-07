"""端口层：数据分类存储规则核验端口（F-DATA-04）。

应用层只依赖本协议；文件系统与 SQLite 的具体探测由适配器实现，
并由 ``bootstrap`` 装配（C-ARCH-02/05）。
"""

from __future__ import annotations

from typing import Protocol

from nom.domain.data_classification import StorageObjectObservation, StorageRule

__all__ = ["DataCatalogProbe"]


class DataCatalogProbe(Protocol):
    """按存储规则探测运行侧实际落盘对象。"""

    def probe(self, rule: StorageRule) -> tuple[StorageObjectObservation, ...]:
        """返回该分类下各存储对象的字段观测。

        无法核验时必须返回空 ``observed_fields``，禁止用猜测值填充。
        """
        ...
