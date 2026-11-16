"""服务健康响应契约（D-02、ADR-0006 §2）。

``GET /health`` 为每个服务进程的统一探针端点；与 ``GET /api/health``
和 ``nom --check`` 共用同一探测实现（C-OBS-07）。
匿名口径只暴露检查项名称与是否通过，不含路径、主机与失败细节。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["API_VERSION", "HealthCheckItem", "ServiceHealth"]

API_VERSION = "v1"


class HealthCheckItem(BaseModel):
    """单条健康检查项（匿名口径）。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(description="检查项名称")
    ok: bool = Field(description="是否通过")


class ServiceHealth(BaseModel):
    """服务健康响应。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    api_version: Literal["v1"] = API_VERSION
    service: str = Field(description="服务名称")
    port: int = Field(description="服务监听端口")
    status: Literal["ok", "degraded"] = Field(description="总体状态")
    version: str = Field(description="应用版本")
    checks: tuple[HealthCheckItem, ...] = ()
