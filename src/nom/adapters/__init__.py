"""适配器层：端口的具体实现（DB、仿真、模型、时钟、ID、平台）。

本层只允许被 ``nom.bootstrap`` 装配（C-ARCH-02/05）。其他层不得直接导入
本层具体实现；需要能力时依赖 ``nom.ports`` 中的协议。
"""

from __future__ import annotations

__all__: list[str] = []
