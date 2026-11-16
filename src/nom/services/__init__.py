"""服务化运行时（D-02/D-03、ADR-0006）。

按 ADR-0006 拆分为 5 个可独立启动的进程服务：

- ``nom-api``   8080  对外入口（经 nginx）
- ``nom-writer`` 8090 进程间唯一写者
- ``nom-rules``  8091 特征/规则计算
- ``nom-model``  8092 模型/预测
- ``nom-report`` 8093 报表与导出

本包只负责服务注册表、进程间契约、回环写客户端与运行时装配；
具体业务装配仍由 ``nom.bootstrap`` 负责（C-ARCH-02/05）。
"""

from __future__ import annotations

from nom.services.registry import (
    SERVICE_NAMES,
    SERVICE_SPECS,
    ServiceSpec,
    get_spec,
    internal_base_url,
    is_loopback_host,
)

__all__ = [
    "SERVICE_NAMES",
    "SERVICE_SPECS",
    "ServiceSpec",
    "get_spec",
    "internal_base_url",
    "is_loopback_host",
]
