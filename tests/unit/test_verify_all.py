"""``deploy/linux/verify_all.sh`` 静态校验（G20 / 8.1.1、8.1.2）。

本机为 Windows，不执行真实 Linux 验证；此处只断言脚本结构与关键步骤齐全，
并由 ``bash -n`` 做语法检查（bash 不可用时跳过）。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "deploy" / "linux" / "verify_all.sh"


@pytest.fixture(scope="module")
def text() -> str:
    assert SCRIPT.is_file(), "verify_all.sh 不存在"
    return SCRIPT.read_text(encoding="utf-8")


def test_script_exists() -> None:
    assert SCRIPT.is_file()


def test_strict_mode(text: str) -> None:
    assert "set -euo pipefail" in text


def test_key_steps_present(text: str) -> None:
    """安装校验、--check、页面、静态资源、核心 API、systemd 六步齐全。"""
    assert "verify.sh" in text
    assert "--check" in text
    assert "PAGES=(" in text and "/wallboard" in text
    assert "STATIC_ASSETS=(" in text
    assert "CORE_APIS=(" in text and "/api/health" in text
    assert "systemd-analyze verify" in text
    assert "nom-backup.timer" in text


def test_json_report_output(text: str) -> None:
    """必须输出带时间戳的 JSON 报告，并支持 --report。"""
    assert "verify-report-" in text
    assert "--report=*" in text
    assert "printf '{\\n'" in text
    assert '"steps"' in text
    assert '"failures"' in text


def test_exit_code_semantics(text: str) -> None:
    assert "FAILURES=$((FAILURES + 1))" in text
    assert "exit 0" in text
    assert "exit 1" in text


def test_bash_syntax() -> None:
    """bash -n 语法检查；缺少 bash 时跳过（不掩盖失败）。"""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("本机无 bash，无法执行 bash -n")
    result = subprocess.run(
        [bash, "-n", str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
