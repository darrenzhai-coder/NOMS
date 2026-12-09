"""知识库入库管道：复制、规范化、切片、FTS5 索引与检索验证。

用法：
    python scripts/kb_ingest.py --stage all
    python scripts/kb_ingest.py --stage verify --query 共因失效
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "NOM_KB_Seven_Batch_Cumulative_Delivery" / "NOM_KB_Cumulative" / "datasets" / "kb"
DST = ROOT / "datasets" / "kb"
INDEX_DIR = DST / "index"
INDEX_DB = INDEX_DIR / "kb.sqlite"

BASE_FIELDS = [
    "doc_id",
    "title",
    "doc_type",
    "category",
    "equipment_type",
    "fault_mode_code",
    "version",
    "effective_date",
    "expiry_date",
    "classification",
    "owner_dept",
    "view_roles",
    "source_path",
    "file_format",
    "page_count",
    "has_tables",
    "has_images",
    "ocr_required",
    "language",
    "status",
    "notes",
    "ingest_mode",
]

DOC_TYPES = {
    "procedure",
    "maintenance",
    "manual",
    "case",
    "standard",
    "fmea",
    "training",
    "other",
}
LANG_MAP = {"English": "en", "Chinese": "zh", "中文": "zh"}
CHUNK_MIN = 400
CHUNK_MAX = 800
CJK_RE = re.compile(r"([\u4e00-\u9fff])")


def cjk_spaced(text: str) -> str:
    """汉字两侧加空格，使 unicode61 分词支持任意长度的中文查询。"""
    return CJK_RE.sub(r" \1 ", text)


@dataclass(frozen=True)
class Section:
    index: int
    title: str
    body: str


def copy_tree() -> int:
    if not SRC.exists():
        raise SystemExit(f"source missing: {SRC}")
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    return sum(1 for _ in (DST / "source").glob("*"))


def normalize_manifest() -> tuple[int, dict[str, int]]:
    path = DST / "manifest.csv"
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    stats = {"file_format_fixed": 0, "language_fixed": 0, "ingest_mode_added": 0}
    for row in rows:
        fmt = row.get("file_format", "").strip()
        if fmt not in {"pdf", "docx", "md", "xlsx", "scan"}:
            row["file_format"] = "md"
            stats["file_format_fixed"] += 1
        lang = row.get("language", "").strip()
        if lang in LANG_MAP:
            row["language"] = LANG_MAP[lang]
            stats["language_fixed"] += 1
        if row.get("doc_type") not in DOC_TYPES:
            row["doc_type"] = "other"
        if not row.get("ingest_mode"):
            row["ingest_mode"] = "dev"
            stats["ingest_mode_added"] += 1
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=BASE_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in BASE_FIELDS})
    return len(rows), stats


def split_sections(text: str) -> list[Section]:
    parts = re.split(r"(?m)^##\s+", text)
    sections: list[Section] = []
    if parts and parts[0].strip():
        sections.append(Section(0, "前言", parts[0].strip()))
    for raw in parts[1:]:
        lines = raw.splitlines()
        if not lines:
            continue
        title = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        if body:
            sections.append(Section(len(sections), title, body))
    return sections


def pack_paragraphs(body: str) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        candidate = f"{buf}\n\n{para}".strip() if buf else para
        if len(candidate) > CHUNK_MAX and buf:
            chunks.append(buf)
            buf = para
        else:
            buf = candidate
    if buf:
        chunks.append(buf)
    return chunks


def build_chunks(rows: list[dict[str, str]]) -> int:
    total = 0
    for row in rows:
        doc_id = row["doc_id"]
        src = DST / row["source_path"]
        if not src.exists():
            candidates = list((DST / "source" / doc_id).glob("*.md"))
            if not candidates:
                continue
            src = candidates[0]
        text = src.read_text(encoding="utf-8")
        out_path = DST / "source" / doc_id / "chunks.jsonl"
        records: list[dict[str, object]] = []
        for section in split_sections(text):
            for seq, body in enumerate(pack_paragraphs(section.body)):
                if len(body) < 30:
                    continue
                records.append(
                    {
                        "doc_id": doc_id,
                        "chunk_id": f"{doc_id}#s{section.index:02d}#{seq:03d}",
                        "title": row["title"],
                        "section": section.title,
                        "text": body,
                        "classification": row["classification"],
                        "view_roles": row["view_roles"],
                        "status": row["status"],
                        "ingest_mode": row["ingest_mode"],
                        "page": None,
                    }
                )
        with out_path.open("w", encoding="utf-8") as fh:
            for record in records:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        total += len(records)
    return total


def build_index() -> tuple[int, str]:
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    if INDEX_DB.exists():
        INDEX_DB.unlink()
    tokenizer = "unicode61"
    conn = sqlite3.connect(INDEX_DB)
    try:
        conn.execute(
            "CREATE TABLE kb_docs (doc_id TEXT PRIMARY KEY, title TEXT, doc_type TEXT, "
            "status TEXT, classification TEXT, view_roles TEXT, ingest_mode TEXT)"
        )
        conn.execute(
            "CREATE TABLE kb_chunks (chunk_id TEXT PRIMARY KEY, doc_id TEXT, title TEXT, "
            "section TEXT, text TEXT, classification TEXT, view_roles TEXT, "
            "status TEXT, ingest_mode TEXT)"
        )
        conn.execute(
            f"CREATE VIRTUAL TABLE kb_fts USING fts5(chunk_id, title, section, text, tokenize='{tokenizer}')"
        )
        rows = list(csv.DictReader((DST / "manifest.csv").open(encoding="utf-8-sig")))
        for row in rows:
            conn.execute(
                "INSERT INTO kb_docs VALUES (?,?,?,?,?,?,?)",
                (
                    row["doc_id"],
                    row["title"],
                    row["doc_type"],
                    row["status"],
                    row["classification"],
                    row["view_roles"],
                    row["ingest_mode"],
                ),
            )
        count = 0
        for path in sorted((DST / "source").glob("*/chunks.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                conn.execute(
                    "INSERT INTO kb_chunks VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        item["chunk_id"],
                        item["doc_id"],
                        item["title"],
                        item["section"],
                        item["text"],
                        item["classification"],
                        item["view_roles"],
                        item["status"],
                        item["ingest_mode"],
                    ),
                )
                conn.execute(
                    "INSERT INTO kb_fts VALUES (?,?,?,?)",
                    (
                        item["chunk_id"],
                        cjk_spaced(item["title"]),
                        cjk_spaced(item["section"]),
                        cjk_spaced(item["text"]),
                    ),
                )
                count += 1
        conn.commit()
    finally:
        conn.close()
    return count, tokenizer


def verify(query: str, limit: int = 5) -> list[tuple[str, str, str]]:
    if not INDEX_DB.exists():
        raise SystemExit("index missing, run --stage index first")
    conn = sqlite3.connect(INDEX_DB)
    try:
        rows = conn.execute(
            "SELECT c.doc_id, c.section, c.text, c.ingest_mode FROM kb_fts f "
            "JOIN kb_chunks c ON c.chunk_id = f.chunk_id "
            "WHERE kb_fts MATCH ? LIMIT 200",
            (cjk_spaced(query),),
        ).fetchall()
        rows = [row for row in rows if query in row[2]][:limit]
    finally:
        conn.close()
    return [(row[0], row[1], row[3]) for row in rows]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--stage", default="all", choices=["all", "copy", "normalize", "chunk", "index", "verify"]
    )
    parser.add_argument("--query", default="可靠性")
    args = parser.parse_args()

    if args.stage in {"all", "copy"}:
        print(f"copied source dirs: {copy_tree()}")
    if args.stage in {"all", "normalize"}:
        count, stats = normalize_manifest()
        print(f"manifest rows: {count}, {stats}")
    if args.stage in {"all", "chunk"}:
        print(
            f"chunks written: {build_chunks(list(csv.DictReader((DST / 'manifest.csv').open(encoding='utf-8-sig'))))}"
        )
    if args.stage in {"all", "index"}:
        count, tokenizer = build_index()
        print(f"indexed chunks: {count}, tokenizer: {tokenizer}")
    if args.stage in {"all", "verify"}:
        results = verify(args.query)
        print(f"query: {args.query}, hits: {len(results)}")
        for doc_id, section, mode in results:
            print(f"  {doc_id} | {section} | {mode}")


if __name__ == "__main__":
    main()
