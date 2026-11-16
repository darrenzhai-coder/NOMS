"""服务注册表与端口表（D-02/D-03、ADR-0006 §1/§2）。

服务发现不引入注册中心：端口表在本地静态定义，可通过
``NOM_SERVICE_<NAME>_PORT`` 环境变量或 CLI ``--port`` 覆盖。
仅 ``nom-api`` 允许对外监听，其余服务强制回环（ADR-0006 §4）。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

__all__ = [
    "SERVICE_NAMES",
    "SERVICE_SPECS",
    "ServiceSpec",
    "get_spec",
    "internal_base_url",
    "is_loopback_host",
    "resolve_port",
]

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


@dataclass(frozen=True, slots=True)
class ServiceSpec:
    """单个服务进程的静态描述。"""

    name: str
    default_port: int
    writable: bool
    loopback_only: bool
    description: str


# 端口表（ADR-0006 §1 提议值，待业主端口规划确认后调整）。
SERVICE_SPECS: tuple[ServiceSpec, ...] = (
    ServiceSpec(
        name="api",
        default_port=8080,
        writable=False,
        loopback_only=False,
        description="HTTP 入口、认证会话、页面渲染与只读查询",
    ),
    ServiceSpec(
        name="writer",
        default_port=8090,
        writable=True,
        loopback_only=True,
        description="进程间唯一写者：业务写、审计写、结果落库、备份调度",
    ),
    ServiceSpec(
        name="rules",
        default_port=8091,
        writable=False,
        loopback_only=True,
        description="时域特征计算；规则引擎待 C-08 闭环前仅承载特征",
    ),
    ServiceSpec(
        name="model",
        default_port=8092,
        writable=False,
        loopback_only=True,
        description="模型推理与 RUL 估计；不参与故障判定与健康评分",
    ),
    ServiceSpec(
        name="report",
        default_port=8093,
        writable=False,
        loopback_only=True,
        description="报表生成与导出；导出审计经 nom-writer 留痕",
    ),
)

SERVICE_NAMES: tuple[str, ...] = tuple(spec.name for spec in SERVICE_SPECS)


def get_spec(name: str) -> ServiceSpec:
    """按名称返回服务描述；未知名称抛 ``ValueError``。"""
    for spec in SERVICE_SPECS:
        if spec.name == name:
            return spec
    raise ValueError(f"未知服务：{name}；可选：{', '.join(SERVICE_NAMES)}")


def is_loopback_host(host: str) -> bool:
    """判断主机名是否为回环地址。"""
    return host.strip().lower() in _LOOPBACK_HOSTS


def resolve_port(name: str, override: int | None = None) -> int:
    """确定服务端口：CLI 覆盖 > 环境变量 > 端口表默认值。"""
    spec = get_spec(name)
    if override is not None:
        return int(override)
    env_key = f"NOM_SERVICE_{name.upper()}_PORT"
    raw = os.environ.get(env_key, "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError:
            pass
    return spec.default_port


def internal_base_url(name: str, *, port: int | None = None) -> str:
    """返回服务的内部回环基地址（禁止外部解析）。"""
    resolved = resolve_port(name) if port is None else int(port)
    return f"http://127.0.0.1:{resolved}"
