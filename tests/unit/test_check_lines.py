"""``scripts/check_lines.py`` 的测试（C-ARCH-08）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_lines import LIMIT, count_effective_lines, main

pytestmark = pytest.mark.unit


def test_counts_only_code_lines(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text(
        "# 注释\n\nx = 1\n\ny = 2  # 行尾注释计入有效行\n",
        encoding="utf-8",
    )
    assert count_effective_lines(path) == 2


def test_returns_zero_for_compliant_tree(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert main([str(tmp_path)]) == 0


def test_returns_failure_when_limit_exceeded(tmp_path: Path) -> None:
    (tmp_path / "big.py").write_text("x = 1\n" * (LIMIT + 1), encoding="utf-8")
    assert main([str(tmp_path)]) == 1


def test_returns_error_for_missing_path(tmp_path: Path) -> None:
    assert main([str(tmp_path / "missing")]) == 2


def test_ignores_non_python_files(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text("x\n" * (LIMIT + 10), encoding="utf-8")
    assert main([str(tmp_path)]) == 0
