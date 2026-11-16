"""审计段导出/导入（D4、ADR-0015）。

- 导出按表实际列动态生成 JSONL，兼容旧列结构与新哈希链结构；
- 导入按目标表实际列过滤；目标表含链字段时以目标库末尾 hash 为起点重算，
  保证恢复合并后仍可通过 ``verify_audit_chain()``；
- 相同 id 的记录跳过，保证恢复流程幂等。
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from nom.db.engine import connect, connect_readonly
from nom.domain.audit import GENESIS_HASH, compute_chain_hash

__all__ = [
    "AUDIT_TABLE",
    "AuditArchiveError",
    "export_audit_segment",
    "import_audit_segment",
]

_LOGGER = logging.getLogger("nom.db.audit_archive")

AUDIT_TABLE = "audit_log"

# 旧列到新列的映射（用于历史归档导入新表）。
_LEGACY_MAP = {
    "actor": "user_id",
    "target_type": "entity_type",
    "target_id": "entity_id",
    "detail_json": "details",
    "ts": "created_at",
}

_CHAIN_FIELDS = (
    "ts",
    "actor",
    "role",
    "action",
    "target_type",
    "target_id",
    "result",
    "request_id",
    "detail_json",
)


class AuditArchiveError(Exception):
    """审计归档失败。"""


def _table_columns(connection: sqlite3.Connection) -> list[str]:
    """返回 ``audit_log`` 的实际列名；表缺失时返回空列表。"""
    rows = connection.execute(f"PRAGMA table_info({AUDIT_TABLE})").fetchall()
    return [str(row[1]) for row in rows]


def export_audit_segment(db_path: Path, output_dir: Path, now: datetime) -> Path:
    """导出当前数据库的审计段为 JSONL（按 rowid 升序）。

    表缺失时写出空文件并告警，不阻断恢复流程（ADR-0015）。
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"数据库不存在：{db_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"audit-{now.strftime('%Y%m%dT%H%M%SZ')}.jsonl"

    connection = connect_readonly(db_path)
    try:
        columns = _table_columns(connection)
        rows = (
            connection.execute(
                f"SELECT {', '.join(columns)} FROM {AUDIT_TABLE} ORDER BY rowid ASC"
            ).fetchall()
            if columns
            else []
        )
    except sqlite3.Error as exc:
        raise AuditArchiveError(f"读取审计日志失败：{exc}") from exc
    finally:
        connection.close()

    if not columns:
        _LOGGER.warning("audit_log 表不存在，导出空审计段：%s", output_path.name)

    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            record = dict(zip(columns, row, strict=True))
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    _LOGGER.info("审计段已导出：%s（%d 条记录）", output_path, len(rows))
    return output_path


def _normalize(record: dict[str, object], columns: set[str]) -> dict[str, object]:
    """把旧格式记录映射到目标列结构。"""
    normalized = dict(record)
    for target, legacy in _LEGACY_MAP.items():
        if target not in normalized and legacy in record:
            normalized[target] = record[legacy]
    normalized.setdefault("role", "unknown")
    normalized.setdefault("result", "success")
    normalized.setdefault("request_id", "")
    normalized.setdefault("detail_json", "{}")
    normalized.setdefault("target_type", "")
    normalized.setdefault("target_id", "")
    normalized.setdefault("actor", "")
    normalized.setdefault("ts", "")
    normalized.setdefault("action", "")
    return {key: value for key, value in normalized.items() if key in columns}


def import_audit_segment(db_path: Path, audit_file: Path) -> int:
    """把审计段合并到数据库，返回实际导入条数。"""
    if not db_path.is_file():
        raise FileNotFoundError(f"数据库不存在：{db_path}")
    if not audit_file.is_file():
        raise FileNotFoundError(f"审计文件不存在：{audit_file}")

    connection = connect(db_path)
    try:
        columns = set(_table_columns(connection))
        if not columns:
            _LOGGER.warning("目标库无 audit_log 表，跳过审计合并：%s", db_path.name)
            return 0
        has_chain = {"prev_hash", "hash"} <= columns
        previous = GENESIS_HASH
        if has_chain:
            last_row = connection.execute(
                f"SELECT hash FROM {AUDIT_TABLE} ORDER BY id DESC LIMIT 1"
            ).fetchone()
            previous = str(last_row[0]) if last_row else GENESIS_HASH

        imported = 0
        with audit_file.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    _LOGGER.warning("跳过无效审计记录：%r...", line[:64])
                    continue
                if not isinstance(raw, dict) or "id" not in raw:
                    continue
                if connection.execute(
                    f"SELECT id FROM {AUDIT_TABLE} WHERE id = ?", (raw["id"],)
                ).fetchone():
                    continue

                record = _normalize(raw, columns)
                if has_chain:
                    fields = {name: str(record.get(name, "")) for name in _CHAIN_FIELDS}
                    record["prev_hash"] = previous
                    record["hash"] = compute_chain_hash(previous, fields)
                    previous = str(record["hash"])

                placeholders = ", ".join("?" for _ in record)
                try:
                    connection.execute(
                        f"INSERT INTO {AUDIT_TABLE} ({', '.join(record)}) VALUES ({placeholders})",
                        tuple(record.values()),
                    )
                    imported += 1
                except sqlite3.Error as exc:
                    _LOGGER.warning("导入审计记录失败：%s", exc)
        connection.commit()
        _LOGGER.info("审计段已合并：%s（%d 条记录）", audit_file, imported)
        return imported
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
