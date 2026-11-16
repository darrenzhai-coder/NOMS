#!/usr/bin/env python
"""导航单一数据源与死链校验（G18 / GB/T 46129—2025 7.5.1）。

校验项：

1. ``nom.pages.PAGES`` 每个条目的模板文件存在且文件名为 ASCII；
2. 每个页面路由都在后端 ``api/routes/pages.py`` 注册（无孤立注册项）；
3. 左侧导航 ``_NAV_PAGES`` 与 ``PAGES`` 派生结果完全一致
   （PAGES 为唯一数据源，导航不得手工维护第二份清单）；
4. ``templates/`` 中无死链（复用 ``LinkChecker``）；
5. 仓库中不得再出现已删除链接（如 ``/settings/password``）。

退出码：0 全通过；1 存在问题；2 输入文件缺失或无法解析。

用法::

    python scripts/check_nav.py
    python scripts/check_nav.py --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nom.application.link_checker import LinkChecker  # noqa: E402
from nom.pages import NAV_EXCLUDED_ROUTES, NAV_ICONS, PAGES, Page  # noqa: E402

__all__ = [
    "BANNED_PATHS",
    "Issue",
    "check_banned",
    "check_templates",
    "derive_nav",
    "evaluate",
    "evaluate_parts",
    "exit_code",
    "extract_backend_routes",
    "main",
]

# 已删除、不得再出现的链接。新增删除项时同步扩充，防止死链回潮。
BANNED_PATHS: tuple[str, ...] = ("/settings/password",)

BACKEND_ROUTE_RE = re.compile(r'@router\.get\(\s*"([^"]+)"')
SCAN_SUFFIXES = {".html", ".js", ".css", ".json", ".md"}


@dataclass(frozen=True, slots=True)
class Issue:
    """一条导航校验问题。"""

    check: str
    detail: str

    def __str__(self) -> str:
        return f"[{self.check}] {self.detail}"


def derive_nav(pages: Sequence[Page]) -> list[dict[str, Any]]:
    """按与 ``build_nav_pages`` 相同的规则从页面清单派生导航项。"""
    return [
        {
            "route": page.route,
            "icon": NAV_ICONS.get(page.icon, "•"),
            "name": page.name,
            "requires_auth": page.requires_auth,
        }
        for page in pages
        if page.route not in NAV_EXCLUDED_ROUTES
    ]


def extract_backend_routes(pages_py: Path) -> set[str]:
    """从后端页面路由文件提取 ``@router.get`` 注册的路径。"""
    if not pages_py.is_file():
        return set()
    text = pages_py.read_text(encoding="utf-8")
    return set(BACKEND_ROUTE_RE.findall(text))


def check_templates(pages: Sequence[Page], templates_dir: Path) -> list[Issue]:
    """每个页面条目必须有对应模板，且文件名 ASCII。"""
    issues: list[Issue] = []
    for page in pages:
        path = templates_dir / page.template
        if not path.is_file():
            issues.append(Issue("template", f"{page.route} 缺少模板 {page.template}"))
        try:
            page.template.encode("ascii")
        except UnicodeEncodeError:
            issues.append(Issue("template", f"{page.route} 模板名非 ASCII: {page.template}"))
    return issues


def check_backend(
    pages: Sequence[Page],
    backend_routes: set[str],
    *,
    backend_available: bool = True,
) -> list[Issue]:
    """页面清单与后端路由注册必须双向一致。"""
    if not backend_available:
        return [Issue("backend", "后端页面路由文件不存在或无法解析")]

    issues: list[Issue] = []
    pages_routes = {page.route for page in pages}
    for route in sorted(pages_routes - backend_routes):
        issues.append(Issue("backend", f"PAGES 路由未在后端注册: {route}"))
    for route in sorted(backend_routes - pages_routes - {"/"}):
        issues.append(Issue("backend", f"后端注册了 PAGES 之外的页面路由: {route}"))
    return issues


def check_nav_consistency(
    nav_pages: Sequence[dict[str, Any]],
    expected: Sequence[dict[str, Any]],
) -> list[Issue]:
    """导航项必须与页面清单派生结果完全一致。"""

    def key(item: dict[str, Any]) -> tuple[str, str, str, bool]:
        return (
            str(item.get("route", "")),
            str(item.get("name", "")),
            str(item.get("icon", "")),
            bool(item.get("requires_auth", False)),
        )

    actual = {key(item) for item in nav_pages}
    want = {key(item) for item in expected}
    issues: list[Issue] = []
    for item in sorted(want - actual):
        issues.append(Issue("nav", f"导航缺少页面: {item[0]}"))
    for item in sorted(actual - want):
        issues.append(Issue("nav", f"导航存在页面清单外条目: {item[0]}"))
    return issues


def check_dead_links(
    templates_dir: Path,
    pages_routes: set[str],
    nav_routes: set[str],
) -> list[Issue]:
    """复用 ``LinkChecker`` 扫描模板死链。"""
    checker = LinkChecker(
        templates_dir=templates_dir,
        pages_routes=pages_routes,
        nav_pages=nav_routes,
    )
    result = checker.check()
    issues = [
        Issue("deadlink", f"{dead.source_file}:{dead.line} -> {dead.href}（{dead.reason}）")
        for dead in result.dead_links
    ]
    sidebar = result.sidebar_consistency
    if sidebar is not None and not sidebar.ok:
        for route in sidebar.missing_in_nav:
            issues.append(Issue("nav", f"侧边栏缺少页面: {route}"))
        for route in sidebar.extra_in_nav:
            issues.append(Issue("nav", f"侧边栏多出未注册页面: {route}"))
    return issues


def _iter_text_files(directories: Iterable[Path]) -> Iterable[Path]:
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix.lower() in SCAN_SUFFIXES:
                yield path


def check_banned(
    directories: Iterable[Path],
    banned: Sequence[str] = BANNED_PATHS,
) -> list[Issue]:
    """扫描文本文件，禁止已删除链接再次出现。"""
    issues: list[Issue] = []
    for path in _iter_text_files(directories):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for token in banned:
            if token in text:
                issues.append(Issue("banned", f"{path.as_posix()} 仍包含已删除链接 {token}"))
    return issues


def evaluate_parts(
    *,
    pages: Sequence[Page],
    templates_dir: Path,
    backend_routes: set[str],
    nav_pages: Sequence[dict[str, Any]],
    scan_dirs: Iterable[Path],
    banned: Sequence[str] = BANNED_PATHS,
    backend_available: bool = True,
) -> list[Issue]:
    """按拆分的输入执行全部校验，便于单元测试注入。"""
    pages_routes = {page.route for page in pages}
    nav_routes = {str(item["route"]) for item in nav_pages}
    issues: list[Issue] = []
    issues.extend(check_templates(pages, templates_dir))
    issues.extend(check_backend(pages, backend_routes, backend_available=backend_available))
    issues.extend(check_nav_consistency(nav_pages, derive_nav(pages)))
    issues.extend(check_dead_links(templates_dir, pages_routes, nav_routes))
    issues.extend(check_banned(scan_dirs, banned))
    return issues


def _load_nav_pages(root: Path) -> list[dict[str, Any]]:
    """读取运行时实际使用的导航清单（``api/routes/pages.py``）。"""
    pages_py = root / "src" / "nom" / "api" / "routes" / "pages.py"
    if not pages_py.is_file():
        return []
    from nom.api.routes.pages import _NAV_PAGES  # noqa: PLC0415

    return [dict(item) for item in _NAV_PAGES]


def evaluate(root: Path) -> list[Issue]:
    """在真实仓库根目录执行全部校验。"""
    templates_dir = root / "templates"
    static_dir = root / "static"
    pages_py = root / "src" / "nom" / "api" / "routes" / "pages.py"
    backend_routes = extract_backend_routes(pages_py)
    nav_pages = _load_nav_pages(root)
    # 只扫描运行时会下发给浏览器的模板与静态资源；docs/ 中的历史说明不算死链。
    scan_dirs = [templates_dir, static_dir]
    return evaluate_parts(
        pages=PAGES,
        templates_dir=templates_dir,
        backend_routes=backend_routes,
        nav_pages=nav_pages,
        scan_dirs=scan_dirs,
        backend_available=pages_py.is_file(),
    )


def exit_code(issues: Sequence[Issue]) -> int:
    """问题清单到退出码：空 → 0，非空 → 1。"""
    return 0 if not issues else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="导航单一数据源与死链校验（G18）")
    parser.add_argument("--root", type=Path, default=ROOT, help="仓库根目录")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    issues = evaluate(args.root)
    code = exit_code(issues)

    if args.json:
        payload = {
            "ok": code == 0,
            "issue_count": len(issues),
            "issues": [asdict(item) for item in issues],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return code

    print("== 导航单一数据源校验（G18）==")
    print(f"页面清单: {len(PAGES)} 条 | 问题: {len(issues)} 条")
    for item in issues:
        print(f"[FAIL] {item}")
    print("结论: " + ("通过" if code == 0 else "不通过"))
    return code


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
