"""Windows 产物冒烟（AC-01）。

仅在 Windows 上运行；产物路径见 ``conftest.py``。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows 产物只能在 Windows 上运行",
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_windows_artifact_smoke(
    windows_artifact: Path,
    free_port: int,
    tmp_path: Path,
) -> None:
    """对 Windows onedir 产物执行完整冒烟并断言返回 0。"""
    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "smoke_test.py"),
            "--artifact",
            str(windows_artifact),
            "--base-url",
            f"http://127.0.0.1:{free_port}",
            "--platform",
            "windows",
            "--data-dir",
            str(tmp_path / "data"),
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
