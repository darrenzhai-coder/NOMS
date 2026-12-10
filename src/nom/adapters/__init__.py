"""适配器层：端口的具体实现（DB、仿真、模型、时钟、ID、平台）。

本层只允许被 ``nom.bootstrap`` 装配（C-ARCH-02/05）。其他层不得直接导入
本层具体实现；需要能力时依赖 ``nom.ports`` 中的协议。

包级不聚合导出具体实现，避免导入 ``nom.adapters`` 时加载全部适配器及其重依赖
（冷启动 F-SYS-13）。请直接从具体模块导入，例如
``from nom.adapters.quality_gate import check_quality``。
"""

from __future__ import annotations

__all__: list[str] = []
