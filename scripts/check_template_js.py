"""校验模板内联脚本的 JavaScript 语法（node --check）。

用法：
    .venv/Scripts/python.exe scripts/check_template_js.py

背景：SPA 的页面脚本由 app.js 以 IIFE 包裹后动态执行。若脚本本身存在
语法错误，整段不执行，表现为“页面加载失败”。本脚本在提交前拦截此类问题。
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
SCRIPT_PATTERN = re.compile(r"<script(?P<attrs>[^>]*)>(?P<code>.*?)</script>", re.S)


def main() -> int:
    node = shutil.which("node")
    if node is None:
        print("SKIP 未找到 node，跳过模板脚本语法校验")
        return 0

    failures = 0
    checked = 0
    for path in sorted(TEMPLATES.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        for index, match in enumerate(SCRIPT_PATTERN.finditer(text), start=1):
            if "src=" in match.group("attrs"):
                continue
            code = match.group("code").strip()
            # 含 Jinja 插值的脚本无法离线校验，跳过并提示
            if not code or "{{" in code or "{%" in code:
                continue

            checked += 1
            wrapped = "(function(){\n" + code + "\n})();"
            with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8"
            ) as handle:
                handle.write(wrapped)
                temp_path = Path(handle.name)

            try:
                result = subprocess.run(
                    [node, "--check", str(temp_path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
            finally:
                temp_path.unlink(missing_ok=True)

            if result.returncode != 0:
                failures += 1
                print(f"FAIL  {path.name} script#{index}")
                print((result.stderr or result.stdout).strip()[:500])
            else:
                print(f"OK    {path.name} script#{index}")

    print()
    print(f"共校验 {checked} 段内联脚本，失败 {failures} 段")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
