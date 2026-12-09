"""知识库配置段解析（AC-KB-01）。

从 ``config_loader`` 拆出，避免该文件继续膨胀（本模块不读 YAML、不读环境变量，
只接收已合并的 ``kb`` 段映射）。
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from nom.adapters.config_helpers import require_bool, require_str
from nom.application.config import KbConfig

__all__ = ["build_kb_config"]


def _path(section: Mapping[str, Any], key: str, default: str, data_dir: Path) -> Path:
    """展开 ``${DATA_DIR}`` 占位符；保留相对路径交由适配器定位。"""
    raw = require_str(section, key, default).replace("${DATA_DIR}", str(data_dir))
    return Path(raw)


def build_kb_config(section: Mapping[str, Any], data_dir: Path) -> KbConfig:
    """解析 ``kb`` 段；缺省值与 ``config/default.yaml`` 保持一致。"""
    return KbConfig(
        include_demo=require_bool(section, "include_demo", True),
        dev_mode=require_bool(section, "dev_mode", True),
        manifest=_path(section, "manifest", "datasets/kb/manifest.csv", data_dir),
        index=_path(section, "index", "datasets/kb/index/kb.sqlite", data_dir),
    )
