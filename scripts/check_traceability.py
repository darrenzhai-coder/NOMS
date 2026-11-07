#!/usr/bin/env python
"""GB/T 46129 合规矩阵追溯校验（G01）。

核对 ``docs/compliance/gbt46129-matrix.md`` 是否满足以下规则（见矩阵第 6 节）：

1. 强制条款（类型以"应"开头）必须已归属；
2. 归属列引用的 ``F-xxx`` 必须存在于主文档功能总表；
3. ``F-`` 片段但不符合 ``F-<域>-<序号>`` 的视为编号不合规（防止预填编号）；
4. 引用的 ``豁免(E-xx)`` 必须在 ``docs/exceptions.md`` 有台账。

本脚本只校验"条款是否有着落"，不校验"是否已验证"；矩阵状态为"部分/不满足"
的条目即使通过本校验，也不得对外宣称符合标准。

用法::

    python scripts/check_traceability.py
    python scripts/check_traceability.py --json

退出码：0 全通过；1 存在失败；2 输入文件缺失或无法解析。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

__all__ = [
    "Finding",
    "Report",
    "evaluate",
    "extract_f_ids",
    "find_bad_fragments",
    "is_mandatory",
    "main",
    "parse_exception_ids",
    "parse_matrix",
    "parse_spec_function_ids",
]

CLAUSE_RE = re.compile(r"^[6-9](?:\.\d+){1,3}$")
F_ID_RE = re.compile(r"F-[A-Z]+-\d{2}")
F_PREFIX_RE = re.compile(r"F-[A-Z]+")
EXEMPT_RE = re.compile(r"豁免\((E-\d{2})\)")
EXCEPTION_HEADING_RE = re.compile(r"^###\s+(E-\d{2})\b", re.MULTILINE)
SPEC_SECTION_RE = re.compile(r"^###\s+3\.1\s+功能总表\s*$")
NON_SOFTWARE_MARK = "非软件（承担方："
TODO_F_MARK = "待补 F（"

DEFAULT_MATRIX = Path("docs/compliance/gbt46129-matrix.md")
DEFAULT_SPEC = Path("# NOM 文档 v1.md")
DEFAULT_EXCEPTIONS = Path("docs/exceptions.md")


@dataclass(frozen=True)
class Row:
    """矩阵中的一条条款记录。"""

    line: int
    article: str
    kind: str
    owner: str
    raw: str


@dataclass(frozen=True)
class Finding:
    """一条校验失败记录。"""

    article: str
    line: int
    reason: str


@dataclass
class Report:
    """校验结果汇总。"""

    mandatory: int = 0
    total: int = 0
    owned: int = 0
    pending: int = 0
    by_f: int = 0
    by_todo: int = 0
    by_supplier: int = 0
    exemptions: int = 0
    failures: list[Finding] = field(default_factory=list)

    @property
    def failed(self) -> int:
        return len(self.failures)

    @property
    def optional(self) -> int:
        return self.total - self.mandatory

    def to_dict(self) -> dict[str, object]:
        return {
            "total": self.total,
            "mandatory": self.mandatory,
            "optional": self.optional,
            "owned": self.owned,
            "pending": self.pending,
            "by_f": self.by_f,
            "by_todo": self.by_todo,
            "by_supplier": self.by_supplier,
            "exemptions": self.exemptions,
            "failed": self.failed,
            "failures": [asdict(item) for item in self.failures],
        }


def parse_matrix(text: str) -> list[Row]:
    """解析矩阵中所有条款行；非条款行（表头、统计表）自动跳过。"""
    rows: list[Row] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 5:
            continue
        article = cells[0]
        if not CLAUSE_RE.match(article):
            continue
        rows.append(Row(line=lineno, article=article, kind=cells[2], owner=cells[3], raw=stripped))
    return rows


def is_mandatory(kind: str) -> bool:
    """类型列以"应"开头即强制条款；"宜/可/描述"不参与失败判定。"""
    return kind.strip().startswith("应")


def extract_f_ids(text: str) -> list[str]:
    """提取格式合规的 F 编号，保持出现顺序并去重。"""
    return list(dict.fromkeys(F_ID_RE.findall(text)))


def find_bad_fragments(text: str) -> list[str]:
    """找出形如 ``F-RBAC`` 的不合规编号片段（合法编号先剔除）。"""
    residue = F_ID_RE.sub("", text)
    return list(dict.fromkeys(F_PREFIX_RE.findall(residue)))


def parse_spec_function_ids(text: str) -> set[str]:
    """解析主文档 ``### 3.1 功能总表`` 节内的 F 编号。

    按节标题定位而非硬编码行号，避免文档增删导致校验失效。
    """
    ids: set[str] = set()
    inside = False
    for line in text.splitlines():
        stripped = line.strip()
        if SPEC_SECTION_RE.match(stripped):
            inside = True
            continue
        if inside and stripped.startswith("### "):
            break
        if inside:
            ids.update(F_ID_RE.findall(stripped))
    return ids


def parse_exception_ids(text: str) -> set[str]:
    """解析豁免台账中的 ``### E-xx`` 标题。"""
    return set(EXCEPTION_HEADING_RE.findall(text))


def _ownership(owner: str, report: Report) -> bool:
    """统计归属构成并返回是否已归属。"""
    has_f = bool(extract_f_ids(owner))
    has_todo = TODO_F_MARK in owner or "待补 F-" in owner
    has_supplier = NON_SOFTWARE_MARK in owner
    if has_f:
        report.by_f += 1
    if has_todo:
        report.by_todo += 1
    if has_supplier:
        report.by_supplier += 1
    return has_f or has_todo or has_supplier


def evaluate(
    rows: list[Row],
    spec_ids: set[str],
    exception_ids: set[str],
) -> Report:
    """按矩阵第 6 节规则逐条判定。"""
    report = Report()
    for row in rows:
        report.total += 1
        for code in EXEMPT_RE.findall(row.raw):
            report.exemptions += 1
            if code not in exception_ids:
                report.failures.append(Finding(row.article, row.line, f"豁免编号无台账: {code}"))

        bad = find_bad_fragments(row.owner)
        if bad:
            report.failures.append(
                Finding(
                    row.article,
                    row.line,
                    "编号格式不合规: " + "、".join(bad),
                )
            )

        missing = [code for code in extract_f_ids(row.owner) if code not in spec_ids]
        if missing:
            report.failures.append(
                Finding(
                    row.article,
                    row.line,
                    "F 编号不在主文档清单: " + "、".join(missing),
                )
            )

        owned = _ownership(row.owner, report)
        if not is_mandatory(row.kind):
            continue

        report.mandatory += 1
        if owned and "待确认" not in row.owner:
            report.owned += 1
            continue

        report.pending += 1
        reason = "归属为空" if not row.owner.strip() else "归属含“待确认”"
        report.failures.append(Finding(row.article, row.line, reason))
    return report


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _print_report(report: Report, spec_count: int, exception_count: int) -> None:
    print("== GB/T 46129 合规矩阵追溯校验 ==")
    print(f"主文档 F 编号: {spec_count} 条 | 豁免台账: {exception_count} 条")
    print(f"条款 {report.total} 条 | 应 {report.mandatory} | 宜/可/描述 {report.optional}")
    print(f"应条款：已归属 {report.owned} | 待确认/空 {report.pending} | 失败 {report.failed}")
    print(
        "归属构成（允许同行重复计数）: "
        f"现有 F {report.by_f} | 待补 F（Gxx）{report.by_todo} | "
        f"非软件承担方 {report.by_supplier}"
    )
    print(f"豁免引用 {report.exemptions} 处（不改变该条归属判定）")
    for item in report.failures:
        print(f"[FAIL] {item.article}（第 {item.line} 行）: {item.reason}")
    print("结论: " + ("不通过" if report.failed else "通过"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GB/T 46129 合规矩阵追溯校验")
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX, help="合规矩阵路径")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC, help="主文档路径")
    parser.add_argument("--exceptions", type=Path, default=DEFAULT_EXCEPTIONS, help="豁免台账路径")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    sources = {}
    for name, path in (
        ("matrix", args.matrix),
        ("spec", args.spec),
        ("exceptions", args.exceptions),
    ):
        content = _read(path)
        if content is None:
            print(f"::error::无法读取 {name}: {path}", file=sys.stderr)
            return 2
        sources[name] = content

    spec_ids = parse_spec_function_ids(sources["spec"])
    if not spec_ids:
        print(f"::error::未在 {args.spec} 找到功能总表 F 编号", file=sys.stderr)
        return 2

    rows = parse_matrix(sources["matrix"])
    if not rows:
        print(f"::error::{args.matrix} 中未解析到任何条款行", file=sys.stderr)
        return 2

    exception_ids = parse_exception_ids(sources["exceptions"])
    report = evaluate(rows, spec_ids, exception_ids)

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        _print_report(report, len(spec_ids), len(exception_ids))
    return 1 if report.failed else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
