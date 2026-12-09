"""知识库 SQLite FTS5 只读仓储（AC-KB-01）。

检索链路：汉字空格化 → FTS5 ``unicode61`` 召回 → Python 层子串过滤。
索引缺失、损坏或查询语法非法时返回空结果，不抛错、不写盘。
"""

from __future__ import annotations

import csv
import logging
import re
import sqlite3
from pathlib import Path

from nom.adapters.kb_index_builder import cjk_spaced, rebuild_index
from nom.application.config import KbConfig
from nom.ports.kb_repository import KbDoc, KbHit

__all__ = ["KbSqliteRepository"]

_LOGGER = logging.getLogger("nom.adapters.kb_sqlite")

_MAX_LIMIT = 500
_SNIPPET_RADIUS = 60
_ROLE_SEPARATORS = re.compile(r"[|,;，；\s]+")
_SAFE_TOKEN = re.compile(r"[^\s\"]+")
_NO_META = ("", "")

_SELECT_COLUMNS = (
    "c.chunk_id, c.doc_id, c.title, c.section, c.text, "
    "c.classification, c.view_roles, c.status, c.ingest_mode"
)


def _repo_root() -> Path:
    """源码态仓库根（``src/nom/adapters`` 上溯三级）。"""
    return Path(__file__).resolve().parents[3]


def _split_roles(value: str) -> tuple[str, ...]:
    """拆分 ``view_roles``（支持 ``|``、逗号、分号、空白）。"""
    return tuple(part for part in _ROLE_SEPARATORS.split(value.strip()) if part)


def _first_existing(candidates: tuple[Path, ...]) -> Path:
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


class KbSqliteRepository:
    """FTS5 索引仓储实现（全部只读打开）。"""

    def __init__(self, *, manifest: Path, index: Path) -> None:
        self._manifest = manifest
        self._index = index
        self._categories: dict[str, tuple[str, str]] = {}
        self._meta_stamp: tuple[int, int] | None = None

    @classmethod
    def from_config(cls, config: KbConfig, *, data_dir: Path | None = None) -> KbSqliteRepository:
        """按配置定位清单与索引。

        相对路径先查 ``data_dir``（运维自定义知识库），再查仓库根
        （内置交付数据）；两处都缺失时仍返回仓库根路径，查询时按空处理。
        """
        root = _repo_root()
        manifest_candidates = (
            (config.manifest,)
            if config.manifest.is_absolute()
            else tuple(
                candidate
                for candidate in (
                    (data_dir / config.manifest) if data_dir is not None else None,
                    root / config.manifest,
                )
                if candidate is not None
            )
        )
        index_candidates = (
            (config.index,)
            if config.index.is_absolute()
            else tuple(
                candidate
                for candidate in (
                    (data_dir / config.index) if data_dir is not None else None,
                    root / config.index,
                )
                if candidate is not None
            )
        )
        return cls(
            manifest=_first_existing(manifest_candidates),
            index=_first_existing(index_candidates),
        )

    # -- 端口实现 ------------------------------------------------------
    def search(self, keyword: str, *, limit: int = 200) -> tuple[KbHit, ...]:
        """关键词检索；``keyword`` 为空或索引缺失时返回空。"""
        needle = keyword.strip()
        if not needle:
            return ()
        rows = self._fts_rows(needle, limit=limit)
        hits: list[KbHit] = []
        for row in rows:
            doc = self._row_to_doc(row)
            if not self._matches(doc, needle):
                continue
            hits.append(KbHit(doc=doc, snippet=self._snippet(doc, needle)))
        return tuple(hits)

    def list_entries(self, *, limit: int = 500) -> tuple[KbDoc, ...]:
        """返回文档级条目（同 ``doc_id`` 只取首个切片）。"""
        conn = self._connect()
        if conn is None:
            return ()
        try:
            rows = conn.execute(
                f"SELECT {_SELECT_COLUMNS} FROM kb_chunks c ORDER BY c.doc_id, c.chunk_id"
            ).fetchall()
        except sqlite3.Error:
            _LOGGER.warning("知识库条目读取失败，按空处理：index=%s", self._index)
            return ()
        finally:
            conn.close()

        seen: set[str] = set()
        docs: list[KbDoc] = []
        for row in rows:
            doc = self._row_to_doc(row)
            if doc.doc_id in seen:
                continue
            seen.add(doc.doc_id)
            docs.append(doc)
            if len(docs) >= min(max(1, limit), _MAX_LIMIT):
                break
        return tuple(docs)

    def rebuild_if_stale(self) -> bool:
        """清单比索引新（或索引缺失）时重建；其余情况不动盘。"""
        if not self._manifest.is_file():
            return False
        if self._index.is_file():
            manifest_mtime = self._manifest.stat().st_mtime
            if self._index.stat().st_mtime >= manifest_mtime:
                return False
        return rebuild_index(
            manifest=self._manifest,
            index=self._index,
            source_dir=self._index.parent.parent / "source",
        )

    # -- 内部实现 ------------------------------------------------------
    def _connect(self) -> sqlite3.Connection | None:
        if not self._index.is_file():
            return None
        try:
            return sqlite3.connect(f"file:{self._index.as_posix()}?mode=ro", uri=True, timeout=2.0)
        except sqlite3.Error:
            _LOGGER.warning("知识库索引无法打开，按空处理：index=%s", self._index)
            return None

    def _fts_rows(self, keyword: str, *, limit: int) -> list[tuple[object, ...]]:
        match = self._match_expression(keyword)
        if not match:
            return ()
        bounded = min(max(1, limit), _MAX_LIMIT)
        conn = self._connect()
        if conn is None:
            return ()
        try:
            return conn.execute(
                f"SELECT {_SELECT_COLUMNS} FROM kb_fts f "
                "JOIN kb_chunks c ON c.chunk_id = f.chunk_id "
                "WHERE kb_fts MATCH ? ORDER BY f.rowid LIMIT ?",
                (match, bounded),
            ).fetchall()
        except sqlite3.Error:
            # 查询语法非法或索引损坏：按无命中处理，不影响接口可用性。
            _LOGGER.warning("知识库检索失败，按无命中处理：keyword=%s", keyword)
            return ()
        finally:
            conn.close()

    @staticmethod
    def _match_expression(keyword: str) -> str:
        """构造 FTS5 MATCH 表达式：汉字空格化 + 逐 token 加引号（AND 语义）。"""
        tokens = [token for token in cjk_spaced(keyword).split() if _SAFE_TOKEN.fullmatch(token)]
        return " ".join(f'"{token}"' for token in tokens)

    @staticmethod
    def _matches(doc: KbDoc, needle: str) -> bool:
        """Python 层子串过滤，消除 FTS 分词召回的超集。"""
        lowered = needle.casefold()
        return (
            lowered in doc.text.casefold()
            or lowered in doc.title.casefold()
            or lowered in doc.section.casefold()
        )

    @staticmethod
    def _snippet(doc: KbDoc, needle: str) -> str:
        """截取命中位置附近片段；标题/章节命中时取正文开头。"""
        position = doc.text.casefold().find(needle.casefold())
        if position < 0:
            return doc.text[: _SNIPPET_RADIUS * 2]
        start = max(0, position - _SNIPPET_RADIUS)
        end = min(len(doc.text), position + len(needle) + _SNIPPET_RADIUS)
        return doc.text[start:end]

    def _row_to_doc(self, row: tuple[object, ...]) -> KbDoc:
        chunk_id, doc_id, title, section, text, classification, view_roles, status, mode = row
        category, updated_at = self._doc_meta(str(doc_id))
        return KbDoc(
            id=str(chunk_id),
            doc_id=str(doc_id),
            title=str(title),
            section=str(section),
            category=category,
            text=str(text),
            updated_at=updated_at,
            classification=str(classification),
            view_roles=_split_roles(str(view_roles)),
            ingest_mode=str(mode),
            page=None,
            status=str(status),
        )

    def _doc_meta(self, doc_id: str) -> tuple[str, str]:
        """返回 ``(category, effective_date)``；清单缺失时返回空串。"""
        return self._load_categories().get(doc_id, _NO_META)

    def _load_categories(self) -> dict[str, tuple[str, str]]:
        """按清单 mtime/大小缓存 ``doc_id → (category, effective_date)``。"""
        if not self._manifest.is_file():
            return {}
        stat = self._manifest.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if stamp == self._meta_stamp:
            return self._categories
        mapping: dict[str, tuple[str, str]] = {}
        try:
            with self._manifest.open(encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    doc_id = (row.get("doc_id") or "").strip()
                    if not doc_id:
                        continue
                    mapping[doc_id] = (
                        (row.get("category") or "").strip(),
                        (row.get("effective_date") or "").strip(),
                    )
        except (OSError, csv.Error):
            _LOGGER.warning("知识库清单读取失败：manifest=%s", self._manifest)
            return {}
        self._categories = mapping
        self._meta_stamp = stamp
        return mapping
