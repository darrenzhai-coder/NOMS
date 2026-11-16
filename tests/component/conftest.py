"""组件测试 fixture：带认证与可选审计的应用。"""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.component.support import AppEnv, build_env

__all__ = ["audit_env", "auth_env"]


@pytest.fixture
def auth_env(tmp_path: Path) -> AppEnv:
    """不启用审计的 RBAC 测试应用。"""
    return build_env(tmp_path, with_audit=False)


@pytest.fixture
def audit_env(tmp_path: Path) -> AppEnv:
    """启用审计的测试应用；结束后关闭写队列。"""
    env = build_env(tmp_path, with_audit=True)
    try:
        yield env
    finally:
        if env.queue is not None:
            env.queue.close()
