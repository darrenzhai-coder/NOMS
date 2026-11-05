"""静态资源硬校验（C-FE-01、AC-PKG-03）。

检查内容：
1. ``static/`` 与 ``templates/`` 下所有文件名必须为 ASCII，且不得含空格。
2. 同一目录内不得存在仅大小写不同的文件（大小写不敏感文件系统上会互相覆盖）。
3. HTML/CSS 中引用的本地 ``/static/**`` 资源必须**按大小写精确存在**。

必须在大小写敏感的文件系统上执行才具有发布意义：本脚本在 Windows/macOS
等大小写不敏感环境返回 2（无法判定），CI 的 Linux runner 返回 0/1。
"""

from __future__ import annotations

import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

__all__ = ["Issue", "check_references", "exact_exists", "is_case_sensitive_fs", "scan"]

_REFERENCE = re.compile(
    r"""(?:src|href)\s*=\s*["'](?P<attr>[^"']+)["']|url\(\s*["']?(?P<css>[^"')]+)""",
    re.IGNORECASE,
)
_SKIP_PREFIXES = ("http://", "https://", "//", "data:", "mailto:", "#", "javascript:")


@dataclass(frozen=True, slots=True)
class Issue:
    """一条静态资源问题。"""

    path: str
    message: str


def exact_exists(root: Path, relative: str) -> bool:
    """按大小写精确判断相对路径是否存在（逐级比对目录项名称）。"""
    current = root
    for part in PurePosixPath(relative).parts:
        if not current.is_dir():
            return False
        names = {child.name for child in current.iterdir()}
        if part not in names:
            return False
        current = current / part
    return current.is_file()


def is_case_sensitive_fs(path: Path) -> bool:
    """探测目标文件系统是否区分大小写。"""
    with tempfile.TemporaryDirectory(dir=path) as probe_dir:
        probe = Path(probe_dir)
        (probe / "nom-case-probe.tmp").write_text("x", encoding="utf-8")
        return not (probe / "NOM-CASE-PROBE.TMP").exists()


def _check_names(root: Path, base: Path) -> list[Issue]:
    """检查 ASCII、空格与大小写冲突。"""
    issues: list[Issue] = []
    seen: dict[str, str] = {}
    for file_path in sorted(base.rglob("*")):
        if not file_path.is_file():
            continue
        relative = file_path.relative_to(root).as_posix()
        if " " in relative:
            issues.append(Issue(relative, "文件名/路径包含空格"))
        try:
            relative.encode("ascii")
        except UnicodeEncodeError:
            issues.append(Issue(relative, "文件名/路径包含非 ASCII 字符"))
        key = relative.lower()
        if key in seen:
            issues.append(Issue(relative, f"与 {seen[key]} 仅大小写不同"))
        else:
            seen[key] = relative
    return issues


def check_references(root: Path, template: Path) -> list[Issue]:
    """校验模板中引用的 ``/static/**`` 资源是否精确存在。"""
    issues: list[Issue] = []
    text = template.read_text(encoding="utf-8")
    relative_template = template.relative_to(root).as_posix()
    for match in _REFERENCE.finditer(text):
        raw = (match.group("attr") or match.group("css") or "").strip()
        if not raw or raw.startswith(_SKIP_PREFIXES):
            continue
        reference = raw.lstrip("/").split("?")[0].split("#")[0]
        if not reference.startswith("static/"):
            continue
        if not exact_exists(root, reference):
            issues.append(Issue(relative_template, f"引用资源不存在或大小写不匹配：/{reference}"))
    return issues


def scan(root: Path) -> list[Issue]:
    """扫描整个仓库的静态资源与模板引用。"""
    issues: list[Issue] = []
    for dirname in ("static", "templates"):
        base = root / dirname
        if base.is_dir():
            issues.extend(_check_names(root, base))
    templates = root / "templates"
    if templates.is_dir():
        for template in sorted(templates.rglob("*.html")):
            issues.extend(check_references(root, template))
    return issues


def has_assets(root: Path) -> bool:
    """判断仓库是否已包含静态资源目录。"""
    return any((root / name).is_dir() for name in ("static", "templates"))


def main(argv: list[str] | None = None) -> int:
    """命令行入口：0 通过、1 有问题、2 环境无法判定。"""
    args = argv if argv is not None else sys.argv[1:]
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[1]

    if not has_assets(root):
        print(f"[SKIP] 未发现 static/ 或 templates/（M3 交付）：{root}")
        return 0

    issues = scan(root)
    for issue in issues:
        print(f"[FAIL] {issue.path}: {issue.message}")
    if issues:
        print(f"共 {len(issues)} 项静态资源问题")
        return 1

    if not is_case_sensitive_fs(root):
        print("[WARN] 当前文件系统大小写不敏感，结果不能作为发布依据；请在 Linux runner 执行")
        return 2

    print(f"[OK] 静态资源校验通过：{root}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
