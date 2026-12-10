"""应用层：用例编排，只依赖领域层与端口（C-ARCH-02）。

包级不聚合导出服务实现，避免导入 ``nom.application`` 时级联加载适配器
（冷启动 F-SYS-13）。请直接从具体模块导入。
"""

from __future__ import annotations

__all__: list[str] = []
