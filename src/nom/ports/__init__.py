"""端口层：跨层依赖的抽象契约。

只放协议与值对象，不放实现，不产生导入副作用。
"""

from __future__ import annotations

from nom.ports.platform import Platform

__all__ = ["Platform"]
