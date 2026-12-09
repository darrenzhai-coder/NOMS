"""校验业务 CSS 不含硬编码十六进制色值（P0-2 门禁）。

口径：
- `tokens.css` 是唯一允许定义色值的文件；
- `print.css` 全量豁免（打印介质必须纯黑白，不能引用主题色）；
- 其余 `static/css/*.css` 中出现 `#rgb` / `#rrggbb` 即判失败。

用法：``python scripts/check_tokens.py``（退出码 0=通过，1=存在硬编码）。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

CSS_DIR = Path(__file__).resolve().parents[1] / "static" / "css"
ALLOWLIST = {"tokens.css", "print.css"}
HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)


def scan(css_dir: Path = CSS_DIR) -> list[tuple[str, list[str]]]:
    """返回 [(文件名, 命中列表)]，仅业务 CSS。"""
    failures: list[tuple[str, list[str]]] = []
    for path in sorted(css_dir.glob("*.css")):
        if path.name in ALLOWLIST:
            continue
        text = path.read_text(encoding="utf-8")
        text = COMMENT_PATTERN.sub("", text)
        hits = HEX_PATTERN.findall(text)
        if hits:
            failures.append((path.name, hits))
    return failures


def main() -> int:
    failures = scan()
    if failures:
        for name, hits in failures:
            sample = ", ".join(hits[:8])
            print(f"[FAIL] {name}: {len(hits)} 处硬编码色（{sample}）")
        print("\n处置：移入 static/css/tokens.css 并以 var(--token) 引用。")
        return 1
    print(f"[OK] 业务 CSS 无硬编码十六进制色（豁免：{', '.join(sorted(ALLOWLIST))}）")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
