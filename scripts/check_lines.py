#!/usr/bin/env python
"""单文件行数上限检查（C-ARCH-08：单文件 ≤ 400 行，不含空行与注释）。

用法::

    python scripts/check_lines.py                # 检查默认目录
    python scripts/check_lines.py src tests      # 只检查指定路径

退出码：0 全部合规；1 存在超限文件；2 参数或读取错误。
"""

from __future__ import annotations

import sys
from pathlib import Path

__all__ = ["DEFAULT_ROOTS", "LIMIT", "count_effective_lines", "main"]

LIMIT = 400
DEFAULT_ROOTS = ("src/nom", "tests", "scripts")


def count_effective_lines(path: Path) -> int:
    """统计有效行数：跳过空行与以 ``#`` 开头的整行注释。"""
    total = 0
    text = path.read_text(encoding="utf-8")
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        total += 1
    return total


def _iter_python_files(root: Path) -> list[Path]:
    """返回根目录下的全部 ``.py`` 文件（排序以保证输出稳定）。"""
    if root.is_file():
        return [root] if root.suffix == ".py" else []
    return sorted(root.rglob("*.py"))


def main(argv: list[str] | None = None) -> int:
    """执行检查并返回退出码。"""
    args = list(sys.argv[1:] if argv is None else argv)
    roots = [Path(item) for item in args] if args else [Path(item) for item in DEFAULT_ROOTS]

    violations: list[tuple[Path, int]] = []
    for root in roots:
        if not root.exists():
            print(f"[FAIL] 路径不存在：{root}", file=sys.stderr)
            return 2
        for path in _iter_python_files(root):
            lines = count_effective_lines(path)
            if lines > LIMIT:
                violations.append((path, lines))

    if violations:
        for path, lines in violations:
            print(f"[FAIL] {path}: {lines} 行（上限 {LIMIT}）", file=sys.stderr)
        return 1

    print(f"[OK] 全部文件有效行数 ≤ {LIMIT}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
