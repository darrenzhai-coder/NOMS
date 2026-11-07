#!/usr/bin/env python
"""数据字典完整性校验（G10）。

校验 ``docs/data-dictionary.md`` 是否覆盖三类数据（时序/结构化/非结构化）及其
必备字段；``--code-root`` 额外核对生产代码引用的 SQLite 表是否已登记。

必备字段来源：GB/T 46129—2025 第 6.1.4.2 条 + ``# NOM 文档 v1.md`` 的 C-DATA-02/07。

用法::

    python scripts/check_schema.py
    python scripts/check_schema.py --code-root src/nom
    python scripts/check_schema.py --json

退出码：0 全通过；1 存在失败；2 输入文件缺失或无法解析。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "CATEGORY_CODES",
    "REQUIRED_FIELDS",
    "Report",
    "evaluate",
    "main",
    "parse_code_tables",
    "parse_entities",
    "parse_sections",
]

CATEGORY_CODES = ("time_series", "structured", "unstructured")
CATEGORY_NAMES = {
    "time_series": "时序数据",
    "structured": "结构化数据",
    "unstructured": "非结构化数据",
}

REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "time_series": ("sensor_id", "observed_at", "value", "quality"),
    "structured": ("id", "created_at", "updated_at"),
    "unstructured": ("id", "sha256", "mime_type", "storage_path", "created_at"),
}

SECTION_RE = re.compile(r"^###\s+3\.\d+\s+.*（(time_series|structured|unstructured)）\s*$")
FIELD_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
TABLE_REF_RE = re.compile(r"(?:INSERT INTO|UPDATE|FROM)\s+([a-z_]+)")
IGNORED_TABLES = {"alembic_version", "sqlite_master", "read_parquet"}

DEFAULT_DICTIONARY = Path("docs/data-dictionary.md")


@dataclass
class Report:
    """校验结果。"""

    categories: list[str] = field(default_factory=list)
    entities: int = 0
    code_tables: int = 0
    failures: list[str] = field(default_factory=list)

    @property
    def failed(self) -> int:
        return len(self.failures)

    def to_dict(self) -> dict[str, object]:
        return {
            "categories": self.categories,
            "entities": self.entities,
            "code_tables": self.code_tables,
            "failed": self.failed,
            "failures": self.failures,
        }


def _cells(line: str) -> list[str]:
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return []
    return [cell.strip() for cell in stripped.strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(set(cell) <= {"-", ":"} for cell in cells)


def parse_sections(text: str) -> dict[str, dict[str, str]]:
    """解析第 3 节各类别的字段表，返回 ``{分类码: {字段名: 类型}}``。"""
    sections: dict[str, dict[str, str]] = {}
    current: str | None = None
    for line in text.splitlines():
        match = SECTION_RE.match(line.strip())
        if match:
            current = match.group(1)
            sections[current] = {}
            continue
        if current and line.strip().startswith("#"):
            current = None
            continue
        if current is None:
            continue
        cells = _cells(line)
        if len(cells) < 3 or _is_separator(cells) or cells[0] == "字段":
            continue
        sections[current][cells[0]] = cells[1]
    return sections


def parse_entities(text: str) -> dict[str, str]:
    """解析第 4 节现状实体清单，返回 ``{实体名: 分类码}``。"""
    entities: dict[str, str] = {}
    inside = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## 4."):
            inside = True
            continue
        if inside and stripped.startswith("## "):
            break
        if not inside:
            continue
        cells = _cells(stripped)
        if len(cells) < 2 or _is_separator(cells) or cells[0] == "实体":
            continue
        entities[cells[0]] = cells[1]
    return entities


def parse_code_tables(root: Path) -> set[str]:
    """扫描生产代码引用的 SQLite 表名。"""
    tables: set[str] = set()
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="replace")
        for name in TABLE_REF_RE.findall(text):
            if name not in IGNORED_TABLES:
                tables.add(name)
    return tables


def evaluate(
    sections: dict[str, dict[str, str]],
    entities: dict[str, str],
    code_tables: set[str] | None = None,
) -> Report:
    """按必备字段规则判定。"""
    report = Report()
    for code in CATEGORY_CODES:
        if code not in sections:
            report.failures.append(f"缺少数据分类小节: {CATEGORY_NAMES[code]}（{code}）")
            continue
        report.categories.append(code)
        fields = sections[code]
        for name in REQUIRED_FIELDS[code]:
            if name not in fields:
                report.failures.append(f"{CATEGORY_NAMES[code]}缺少必备字段: {name}")
        for name, type_name in fields.items():
            if not FIELD_NAME_RE.match(name):
                report.failures.append(f"{CATEGORY_NAMES[code]}字段名不合规: {name}")
            if not type_name:
                report.failures.append(f"{CATEGORY_NAMES[code]}字段缺类型: {name}")

    if not entities:
        report.failures.append("缺少现状实体清单（第 4 节）")
    report.entities = len(entities)
    for name, code in entities.items():
        if code not in CATEGORY_CODES:
            report.failures.append(f"实体分类未知: {name} -> {code}")

    if code_tables is not None:
        report.code_tables = len(code_tables)
        for name in sorted(code_tables - set(entities)):
            report.failures.append(f"代码引用的表未登记: {name}")
    return report


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="数据字典完整性校验")
    parser.add_argument("--dictionary", type=Path, default=DEFAULT_DICTIONARY)
    parser.add_argument("--code-root", type=Path, default=None, help="额外核对代码引用表")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    text = _read(args.dictionary)
    if text is None:
        print(f"::error::无法读取数据字典: {args.dictionary}", file=sys.stderr)
        return 2

    sections = parse_sections(text)
    entities = parse_entities(text)
    if not sections or not entities:
        print(f"::error::{args.dictionary} 结构无法解析", file=sys.stderr)
        return 2

    code_tables = None
    if args.code_root is not None:
        if not args.code_root.is_dir():
            print(f"::error::代码目录不存在: {args.code_root}", file=sys.stderr)
            return 2
        code_tables = parse_code_tables(args.code_root)

    report = evaluate(sections, entities, code_tables)

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print("== 数据字典校验 ==")
        print(f"数据分类: {len(report.categories)}/3 | 登记实体: {report.entities}")
        if code_tables is not None:
            print(f"代码引用表: {report.code_tables}")
        for item in report.failures:
            print(f"[FAIL] {item}")
        print("结论: " + ("不通过" if report.failed else "通过"))
    return 1 if report.failed else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
