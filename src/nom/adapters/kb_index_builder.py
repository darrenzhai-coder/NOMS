"""知识库索引重建（FTS5 unicode61）。

与 ``scripts/kb_ingest.py`` 的算法等价，但不 import 脚本（脚本不是包）。
写入流程：先建临时库、再原子替换，避免半成品索引被读到。

约束：本模块只被 ``KbSqliteRepository.rebuild_if_stale`` 在服务路径调用；
``nom --check`` 为只读自检，不得走到这里。
"""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from pathlib import Path

__all__ = ["CJK_RE", "cjk_spaced", "rebuild_index"]

CJK_RE = re.compile(r"([\u4e00-\u9fff])")
TOKENIZER = "unicode61"

_DOCS_DDL = (
    "CREATE TABLE kb_docs (doc_id TEXT PRIMARY KEY, title TEXT, doc_type TEXT, "
    "status TEXT, classification TEXT, view_roles TEXT, ingest_mode TEXT)"
)
_CHUNKS_DDL = (
    "CREATE TABLE kb_chunks (chunk_id TEXT PRIMARY KEY, doc_id TEXT, title TEXT, "
    "section TEXT, text TEXT, classification TEXT, view_roles TEXT, "
    "status TEXT, ingest_mode TEXT)"
)
_FTS_DDL = (
    "CREATE VIRTUAL TABLE kb_fts USING fts5(chunk_id, title, section, text, tokenize='unicode61')"
)


def cjk_spaced(text: str) -> str:
    """汉字两侧加空格，使 unicode61 分词支持任意长度中文查询。"""
    return CJK_RE.sub(r" \1 ", text)


def _read_manifest(manifest: Path) -> list[dict[str, str]]:
    """读取清单（含 BOM 的 UTF-8 来源文件）。"""
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _iter_chunks(source_dir: Path):
    """按文档遍历 ``chunks.jsonl``；缺文件时跳过。"""
    for path in sorted(source_dir.glob("*/chunks.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            yield json.loads(line)


def _write_index(tmp_path: Path, rows: list[dict[str, str]], source_dir: Path) -> int:
    """把清单与切片写入临时索引库，返回切片数。"""
    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute(_DOCS_DDL)
        conn.execute(_CHUNKS_DDL)
        conn.execute(_FTS_DDL)

        for row in rows:
            conn.execute(
                "INSERT INTO kb_docs VALUES (?,?,?,?,?,?,?)",
                (
                    row.get("doc_id", ""),
                    row.get("title", ""),
                    row.get("doc_type", ""),
                    row.get("status", ""),
                    row.get("classification", ""),
                    row.get("view_roles", ""),
                    row.get("ingest_mode", ""),
                ),
            )
        count = 0
        for item in _iter_chunks(source_dir):
            conn.execute(
                "INSERT OR REPLACE INTO kb_chunks VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    item.get("chunk_id", ""),
                    item.get("doc_id", ""),
                    item.get("title", ""),
                    item.get("section", ""),
                    item.get("text", ""),
                    item.get("classification", ""),
                    item.get("view_roles", ""),
                    item.get("status", ""),
                    item.get("ingest_mode", ""),
                ),
            )
            conn.execute(
                "INSERT INTO kb_fts (chunk_id, title, section, text) VALUES (?,?,?,?)",
                (
                    item.get("chunk_id", ""),
                    cjk_spaced(str(item.get("title", ""))),
                    cjk_spaced(str(item.get("section", ""))),
                    cjk_spaced(str(item.get("text", ""))),
                ),
            )
            count += 1
        conn.commit()
    finally:
        conn.close()
    return count


def rebuild_index(*, manifest: Path, index: Path, source_dir: Path) -> bool:
    """重建索引并原子替换；清单缺失或切片为空时保持原索引不动。

    返回 ``True`` 表示索引文件已被重建。
    """
    if not manifest.is_file():
        return False
    rows = _read_manifest(manifest)
    if not rows or not source_dir.is_dir():
        return False

    index.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = index.with_name(f"{index.name}.tmp")
    if tmp_path.exists():
        tmp_path.unlink()
    try:
        count = _write_index(tmp_path, rows, source_dir)
        if count <= 0:
            return False
        tmp_path.replace(index)
        return True
    except (sqlite3.Error, OSError):
        return False
    finally:
        if tmp_path.exists():
            tmp_path.unlink()
