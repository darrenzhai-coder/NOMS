"""NOMS：核电智能运维平台。

只做辅助决策，不生成可直接下发的生产控制指令。
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _dist_version

__all__ = ["__version__"]

try:
    # 版本号的唯一来源是打包元数据（pyproject.toml），避免多处硬编码漂移。
    __version__ = _dist_version("nom")
except PackageNotFoundError:  # pragma: no cover - 源码未安装时的回退
    __version__ = "26.2.1"
