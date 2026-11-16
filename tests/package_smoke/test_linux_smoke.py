"""Linux 产物冒烟（AC-01、C-TEST-06）。

仅在 Linux 上运行；产物路径见 ``conftest.py``。

测试项：
1. 启动服务并等待 /api/health 就绪
2. 10 个页面返回 200
3. /static/** 资源返回 200
4. 核心 API 返回 200
5. --check 只读自检返回 0
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="Linux 产物只能在 Linux 上运行",
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_linux_smoke(
    linux_artifact: Path,
    free_port: int,
    tmp_path: Path,
) -> None:
    """对 Linux onedir 产物执行完整冒烟并断言返回 0。"""
    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "smoke_test.py"),
            "--artifact",
            str(linux_artifact),
            "--base-url",
            f"http://127.0.0.1:{free_port}",
            "--platform",
            "linux",
            "--data-dir",
            str(tmp_path / "data"),
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, (
        f"Linux 冒烟测试失败\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
