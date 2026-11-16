"""备份框架的测试（Q-05：在线备份 API + 保留策略 + G07 恢复功能）。"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nom.db.backup import (
    MANIFEST_NAME,
    ManifestError,
    backup_name,
    create_backup,
    export_audit_segment,
    import_audit_segment,
    list_backups,
    manifest_path_for,
    prune,
    read_manifest,
    restore_from,
    verify_manifest,
    write_manifest,
)

pytestmark = pytest.mark.unit


def _make_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE t (x INTEGER)")
    connection.execute("INSERT INTO t (x) VALUES (7)")
    connection.commit()
    connection.close()


def test_backup_name_is_ascii_timestamp() -> None:
    moment = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert backup_name(moment) == "nom-20260102T030405Z.db"


def test_backup_copies_content(tmp_path: Path) -> None:
    db_path = tmp_path / "nom.db"
    _make_db(db_path)
    moment = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

    target = create_backup(db_path, tmp_path / "backups", 7, moment)
    assert target.name == "nom-20260102T030405Z.db"

    copy = sqlite3.connect(target)
    try:
        assert copy.execute("SELECT x FROM t").fetchone() == (7,)
    finally:
        copy.close()


def test_backup_requires_existing_database(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        create_backup(tmp_path / "missing.db", tmp_path / "backups", 7, datetime.now(UTC))


def test_prune_keeps_newest_files(tmp_path: Path) -> None:
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    for day in (1, 2, 3):
        (backup_dir / f"nom-2026010{day}T000000Z.db").write_bytes(b"x")

    removed = prune(backup_dir, 2)
    assert [path.name for path in removed] == ["nom-20260101T000000Z.db"]
    assert len(list_backups(backup_dir)) == 2


def test_prune_rejects_non_positive_keep(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        prune(tmp_path, 0)


# ---------- Manifest 测试 ----------


def _create_backup_with_data(tmp_path: Path, data: int = 42) -> Path:
    """创建包含测试数据的备份文件。"""
    db_path = tmp_path / "nom.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute("INSERT INTO t (x) VALUES (?)", (data,))
    conn.commit()
    conn.close()
    return db_path


def test_write_manifest_creates_json_file(tmp_path: Path) -> None:
    """生成 manifest 文件。"""
    backup_path = tmp_path / "backup.db"
    backup_path.write_bytes(b"x" * 100)

    manifest_path = write_manifest(backup_path)
    assert manifest_path.name == MANIFEST_NAME
    assert manifest_path.parent == tmp_path

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert "sha256" in data
    assert data["size"] == 100
    assert "version" in data


def test_write_manifest_rejects_missing_backup(tmp_path: Path) -> None:
    """备份文件不存在时拒绝生成 manifest。"""
    with pytest.raises(FileNotFoundError):
        write_manifest(tmp_path / "missing.db")


def test_read_manifest_returns_dict(tmp_path: Path) -> None:
    """读取 manifest 返回字典。"""
    backup_path = tmp_path / "backup.db"
    backup_path.write_bytes(b"test")
    write_manifest(backup_path)

    manifest = read_manifest(backup_path)
    assert isinstance(manifest, dict)
    assert manifest["backup_name"] == "backup.db"


def test_read_manifest_rejects_missing_file(tmp_path: Path) -> None:
    """manifest 不存在时抛出异常。"""
    with pytest.raises(ManifestError):
        read_manifest(tmp_path / "missing.db")


def test_verify_manifest_passes_for_valid_backup(tmp_path: Path) -> None:
    """校验正确的备份。"""
    backup_path = tmp_path / "backup.db"
    backup_path.write_bytes(b"test data")
    write_manifest(backup_path)

    assert verify_manifest(backup_path) is True


def test_verify_manifest_fails_for_corrupted_backup(tmp_path: Path) -> None:
    """校验损坏的备份。"""
    backup_path = tmp_path / "backup.db"
    backup_path.write_bytes(b"original data")
    write_manifest(backup_path)

    # 篡改备份文件
    backup_path.write_bytes(b"tampered data")

    with pytest.raises(ManifestError, match="校验失败"):
        verify_manifest(backup_path)


def test_manifest_path_for_returns_correct_path(tmp_path: Path) -> None:
    """manifest 路径计算正确。"""
    backup_path = tmp_path / "backups" / "nom-20260102T030405Z.db"
    manifest_path = manifest_path_for(backup_path)
    assert manifest_path.name == MANIFEST_NAME
    assert manifest_path.parent == tmp_path / "backups"


# ---------- 审计导出/导入测试 ----------


def _make_audit_table(conn: sqlite3.Connection) -> None:
    """创建审计日志表。"""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id TEXT PRIMARY KEY,
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            details TEXT,
            created_at TEXT NOT NULL
        )
        """
    )


def test_export_audit_segment_writes_jsonl(tmp_path: Path) -> None:
    """导出审计段为 JSONL 格式。"""
    db_path = tmp_path / "nom.db"
    conn = sqlite3.connect(db_path)
    _make_audit_table(conn)
    conn.execute(
        "INSERT INTO audit_log (id, action, entity_type, entity_id, user_id, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("a1", "login", "user", "u1", "admin", '{"ip": "127.0.0.1"}', "2026-01-01T00:00:00Z"),
    )
    conn.commit()
    conn.close()

    output = export_audit_segment(db_path, tmp_path / "audit", datetime.now(UTC))
    assert output.name.startswith("audit-")
    assert output.name.endswith(".jsonl")

    content = output.read_text(encoding="utf-8")
    assert '"action": "login"' in content


def test_export_audit_segment_rejects_missing_db(tmp_path: Path) -> None:
    """数据库不存在时拒绝导出。"""
    with pytest.raises(FileNotFoundError):
        export_audit_segment(tmp_path / "missing.db", tmp_path / "audit", datetime.now(UTC))


def test_import_audit_segment_merges_records(tmp_path: Path) -> None:
    """导入审计段合并记录。"""
    # 创建目标数据库
    db_path = tmp_path / "nom.db"
    conn = sqlite3.connect(db_path)
    _make_audit_table(conn)
    conn.commit()
    conn.close()

    # 创建审计文件
    audit_file = tmp_path / "audit.jsonl"
    audit_file.write_text(
        json.dumps(
            {
                "id": "a1",
                "action": "login",
                "entity_type": "user",
                "entity_id": "u1",
                "user_id": "admin",
                "details": None,
                "created_at": "2026-01-01T00:00:00Z",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    imported = import_audit_segment(db_path, audit_file)
    assert imported == 1

    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT action FROM audit_log WHERE id='a1'").fetchone()
    conn.close()
    assert row == ("login",)


def test_import_audit_segment_ignores_duplicates(tmp_path: Path) -> None:
    """重复审计记录被忽略。"""
    db_path = tmp_path / "nom.db"
    conn = sqlite3.connect(db_path)
    _make_audit_table(conn)
    conn.execute(
        "INSERT INTO audit_log (id, action, entity_type, entity_id, user_id, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("a1", "login", "user", "u1", "admin", None, "2026-01-01T00:00:00Z"),
    )
    conn.commit()
    conn.close()

    audit_file = tmp_path / "audit.jsonl"
    audit_file.write_text(
        json.dumps(
            {
                "id": "a1",
                "action": "login",
                "entity_type": "user",
                "entity_id": "u1",
                "user_id": "admin",
                "details": None,
                "created_at": "2026-01-01T00:00:00Z",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    imported = import_audit_segment(db_path, audit_file)
    assert imported == 0  # 重复记录被忽略


# ---------- 恢复测试 ----------


def test_restore_from_valid_backup(tmp_path: Path) -> None:
    """从有效备份恢复数据库。"""
    # 创建源数据库
    source_db = tmp_path / "source.db"
    source_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(source_db)
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute("INSERT INTO t (x) VALUES (123)")
    conn.commit()
    conn.close()

    # 创建备份（使用在线备份 API）
    backup_path = tmp_path / "backup.db"
    src_conn = sqlite3.connect(source_db)
    dst_conn = sqlite3.connect(backup_path)
    src_conn.backup(dst_conn)
    dst_conn.close()
    src_conn.close()
    write_manifest(backup_path)

    # 恢复到新位置（没有现有数据库，跳过审计备份）
    target_db = tmp_path / "restored" / "nom.db"
    audit_dir = tmp_path / "audit-archive"
    restore_from(backup_path, target_db, audit_dir, datetime.now(UTC))

    # 验证数据已恢复（使用新连接）
    conn = sqlite3.connect(target_db)
    row = conn.execute("SELECT x FROM t").fetchone()
    conn.close()
    assert row == (123,)


def test_restore_from_rejects_missing_backup(tmp_path: Path) -> None:
    """备份文件不存在时拒绝恢复。"""
    with pytest.raises(FileNotFoundError):
        restore_from(
            tmp_path / "missing.db",
            tmp_path / "target.db",
            tmp_path / "audit",
            datetime.now(UTC),
        )


def test_restore_from_rejects_missing_manifest(tmp_path: Path) -> None:
    """manifest 不存在时拒绝恢复。"""
    backup_path = tmp_path / "backup.db"
    backup_path.write_bytes(b"data")

    with pytest.raises(ManifestError):
        restore_from(
            backup_path,
            tmp_path / "target.db",
            tmp_path / "audit",
            datetime.now(UTC),
        )


def test_restore_from_creates_audit_backup(tmp_path: Path) -> None:
    """恢复前自动备份审计段。"""
    # 创建"当前数据库"（含审计表和数据，模拟已有数据库）
    current_db = tmp_path / "current.db"
    conn = sqlite3.connect(current_db)
    _make_audit_table(conn)
    conn.execute(
        "INSERT INTO audit_log (id, action, entity_type, entity_id, user_id, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("a1", "login", "user", "u1", "admin", None, "2026-01-01T00:00:00Z"),
    )
    conn.commit()
    conn.close()

    # 创建备份（从另一个数据库，也包含 audit_log 表）
    source_db = tmp_path / "source.db"
    conn = sqlite3.connect(source_db)
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute("INSERT INTO t (x) VALUES (42)")
    _make_audit_table(conn)  # 备份也包含 audit_log 表
    conn.commit()
    conn.close()

    backup_path = tmp_path / "backup.db"
    src = sqlite3.connect(source_db)
    dst = sqlite3.connect(backup_path)
    src.backup(dst)
    dst.close()
    src.close()
    write_manifest(backup_path)

    # 恢复（覆盖当前数据库）
    audit_dir = tmp_path / "audit-archive"
    restore_from(backup_path, current_db, audit_dir, datetime.now(UTC))

    # 验证审计备份已创建
    audit_files = list(audit_dir.glob("audit-*.jsonl"))
    assert len(audit_files) == 1


def test_restore_from_merges_audit_after_restore(tmp_path: Path) -> None:
    """恢复后合并审计段。"""
    # 创建原始数据库（含审计表和数据）
    original_db = tmp_path / "original.db"
    conn = sqlite3.connect(original_db)
    _make_audit_table(conn)
    conn.execute(
        "INSERT INTO audit_log (id, action, entity_type, entity_id, user_id, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("a1", "login", "user", "u1", "admin", None, "2026-01-01T00:00:00Z"),
    )
    conn.commit()
    conn.close()

    # 创建备份
    backup_path = tmp_path / "backup.db"
    src = sqlite3.connect(original_db)
    dst = sqlite3.connect(backup_path)
    src.backup(dst)
    dst.close()
    src.close()
    write_manifest(backup_path)

    # 恢复
    target_db = tmp_path / "restored" / "nom.db"
    audit_dir = tmp_path / "audit-archive"
    restore_from(backup_path, target_db, audit_dir, datetime.now(UTC))

    # 验证审计记录已合并
    conn = sqlite3.connect(target_db)
    row = conn.execute("SELECT action FROM audit_log WHERE id='a1'").fetchone()
    conn.close()
    assert row == ("login",)
