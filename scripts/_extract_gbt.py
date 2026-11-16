"""临时脚本：提取 GB/T 46129 PDF 文本（任务完成后删除）。"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    source = root / "GBT+46129-2025.pdf"
    target = root / ".tmp-gbt46129.txt"
    binary = shutil.which("pdftotext")
    if binary is None:
        print("pdftotext not found", file=sys.stderr)
        return 2
    result = subprocess.run(
        [binary, "-layout", "-enc", "UTF-8", str(source), str(target)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        return result.returncode
    text = target.read_text(encoding="utf-8", errors="replace")
    print(f"binary={binary}")
    print(f"chars={len(text)} lines={text.count(chr(10)) + 1}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
