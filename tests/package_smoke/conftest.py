"""产物冒烟测试的公共夹具（C-TEST-06、AC-01）。

产物路径优先取环境变量，其次在 ``dist/`` 下按平台标签查找；
找不到时直接 skip，避免把「未构建」误判为通过。
"""

from __future__ import annotations

import os
import socket
from pathlib import Path

import pytest

PLATFORM_TAGS = {
    "windows": "windows-x86_64",
    "linux": "x86_64-linux-gnu",
}

ENV_NAMES = {
    "windows": "NOM_ARTIFACT_WINDOWS",
    "linux": "NOM_ARTIFACT_LINUX",
}

# 容器镜像标签
CONTAINER_IMAGE = "nom:0.2.0"


def _find_artifact(platform: str) -> Path | None:
    env_value = os.environ.get(ENV_NAMES[platform])
    if env_value:
        path = Path(env_value)
        return path if path.is_dir() else None
    repo_root = Path(__file__).resolve().parents[2]
    candidates = sorted((repo_root / "dist").glob(f"nom-*-{PLATFORM_TAGS[platform]}"))
    return candidates[0] if candidates else None


def _artifact_fixture(platform: str) -> Path:
    artifact = _find_artifact(platform)
    if artifact is None:
        pytest.skip(
            f"未找到 {platform} 产物：设置 {ENV_NAMES[platform]} "
            f"或先运行 scripts/package.py --platform {platform}"
        )
    return artifact


@pytest.fixture
def windows_artifact() -> Path:
    return _artifact_fixture("windows")


@pytest.fixture
def linux_artifact() -> Path:
    return _artifact_fixture("linux")


@pytest.fixture
def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
