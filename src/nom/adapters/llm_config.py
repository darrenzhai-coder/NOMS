"""``llm`` 段配置解析（F-KB-02、ADR-0021）。

从 ``config_loader.py`` 拆出，控制单文件行数（工程红线 ≤400 行）。
本模块只做类型转换，不读取环境变量；密钥优先级在装配层处理。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from nom.adapters.config_helpers import (
    optional_str,
    require_bool,
    require_float,
    require_int,
    require_str,
)
from nom.application.config import LlmConfig

__all__ = ["build_llm_config"]


def build_llm_config(section: Mapping[str, Any]) -> LlmConfig:
    """解析 ``llm`` 段。

    密钥来源优先级：环境变量 ``llm.api_key_env`` → ``local.yaml`` 的
    ``llm.api_key``；``default.yaml`` 不应出现密钥。
    """
    return LlmConfig(
        enabled=require_bool(section, "enabled", False),
        endpoint=require_str(section, "endpoint", "https://api.deepseek.com/v1"),
        model=require_str(section, "model", "deepseek-chat"),
        api_key_env=require_str(section, "api_key_env", "NOM_LLM_API_KEY"),
        api_key=optional_str(section, "api_key"),
        timeout_ms=require_int(section, "timeout_ms", 5000),
        max_tokens=require_int(section, "max_tokens", 512),
        temperature=require_float(section, "temperature", 0.2),
        decision_mode=require_str(section, "decision_mode", "advisory"),
    )
