"""对象存储、质量枚举与数据分类测试（F-EQ-03 / F-DATA-04）。

从 ``test_quality.py`` 拆出以满足单文件 ≤400 行红线。
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nom.adapters.object_store import ObjectStore
from nom.domain.data_classification import DataCategory, StorageField, StorageRule
from nom.domain.quality import QUALITY_VALUES
from nom.domain.quality import QualityGrade as DomainQualityGrade
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------


class _FixedClock(Clock):
    """确定性时钟。"""

    def __init__(self, value: datetime) -> None:
        self.value = value

    def now_utc(self) -> datetime:
        return self.value


class _FixedIdGen(IdGen):
    """确定性标识生成器。"""

    def __init__(self, prefix: str = "test") -> None:
        self._prefix = prefix
        self._counter = 0

    def new_id(self) -> str:
        self._counter += 1
        return f"{self._prefix}-{self._counter:04d}"


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)
_CLOCK = _FixedClock(_NOW)
_IDGEN = _FixedIdGen()


# ---------------------------------------------------------------------------
# ObjectStore 增强测试（非结构化落盘）
# ---------------------------------------------------------------------------


class TestObjectStoreEnhanced:
    """对象存储增强测试：元数据 UPSERT。"""

    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        return tmp_path / "test.db"

    @pytest.fixture
    def data_dir(self, tmp_path: Path) -> Path:
        return tmp_path / "data"

    def _init_db(self, db_path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(db_path)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS objects (
                id TEXT PRIMARY KEY,
                sha256 TEXT NOT NULL UNIQUE,
                mime_type TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_objects_sha256 ON objects (sha256)")
        conn.commit()
        return conn

    def test_store_and_upsert(self, data_dir: Path, db_path: Path) -> None:
        """测试存储与元数据 UPSERT。"""
        store = ObjectStore(
            data_dir=data_dir,
            db_path=db_path,
            clock=_CLOCK,
            idgen=_IDGEN,
        )
        store.ensure_directory()
        conn = self._init_db(db_path)
        try:
            content = b"test content"
            ref1 = store.store(content=content, mime_type="text/plain", conn=conn)

            # 第一次存储
            assert ref1.sha256 == hashlib.sha256(content).hexdigest()
            assert ref1.mime_type == "text/plain"
            assert ref1.size == len(content)

            # 再次存储相同内容（幂等 UPSERT）
            ref2 = store.store(content=content, mime_type="text/plain", conn=conn)
            assert ref2.sha256 == ref1.sha256

            # 验证元数据
            cursor = conn.execute("SELECT * FROM objects WHERE sha256=?", (ref1.sha256,))
            row = cursor.fetchone()
            assert row is not None
            assert row[1] == ref1.sha256
        finally:
            conn.close()

    def test_store_detect_mime_type(self, data_dir: Path, db_path: Path) -> None:
        """测试自动识别媒体类型。"""
        store = ObjectStore(
            data_dir=data_dir,
            db_path=db_path,
            clock=_CLOCK,
            idgen=_IDGEN,
        )
        store.ensure_directory()
        conn = self._init_db(db_path)
        try:
            # PNG magic number
            png_content = b"\x89PNG\r\n\x1a\n" + b"rest"
            ref = store.store(content=png_content, conn=conn)
            assert ref.mime_type == "image/png"
        finally:
            conn.close()

    def test_store_capacity_limit(self, data_dir: Path, db_path: Path) -> None:
        """测试存储容量限制。"""
        store = ObjectStore(
            data_dir=data_dir,
            db_path=db_path,
            clock=_CLOCK,
            idgen=_IDGEN,
            max_bytes=10,
        )
        store.ensure_directory()
        conn = self._init_db(db_path)
        try:
            with pytest.raises(RuntimeError, match="STORAGE_EXHAUSTED"):
                store.store(content=b"x" * 100, conn=conn)
        finally:
            conn.close()

    def test_read_nonexistent(self, data_dir: Path, db_path: Path) -> None:
        """测试读取不存在的对象。"""
        store = ObjectStore(
            data_dir=data_dir,
            db_path=db_path,
            clock=_CLOCK,
            idgen=_IDGEN,
        )
        with pytest.raises(FileNotFoundError):
            store.read(storage_path="nonexistent")

    def test_exists(self, data_dir: Path, db_path: Path) -> None:
        """测试对象存在性检查。"""
        store = ObjectStore(
            data_dir=data_dir,
            db_path=db_path,
            clock=_CLOCK,
            idgen=_IDGEN,
        )
        store.ensure_directory()
        conn = self._init_db(db_path)
        try:
            content = b"test"
            ref = store.store(content=content, conn=conn)
            assert store.exists(sha256=ref.sha256)
            assert not store.exists(sha256="0" * 64)
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# 质量位枚举一致性测试
# ---------------------------------------------------------------------------


class TestQualityValuesConsistency:
    """测试质量位枚举与领域定义一致。"""

    def test_quality_values(self) -> None:
        assert {"good", "suspect", "bad", "missing", "unknown"} == QUALITY_VALUES

    def test_quality_grade_values(self) -> None:
        assert set(DomainQualityGrade.__members__.keys()) == {
            "GOOD",
            "SUSPECT",
            "BAD",
            "MISSING",
            "UNKNOWN",
        }

    def test_quality_grade_ok(self) -> None:
        assert DomainQualityGrade.GOOD.ok() is True
        assert DomainQualityGrade.SUSPECT.ok() is True
        assert DomainQualityGrade.BAD.ok() is False
        assert DomainQualityGrade.MISSING.ok() is True
        assert DomainQualityGrade.UNKNOWN.ok() is True


# ---------------------------------------------------------------------------
# 数据分类与存储规则测试（F-DATA-04）
# ---------------------------------------------------------------------------


class TestDataClassificationForStorage:
    """数据分类与存储规则测试。"""

    def test_unstructured_rule_fields(self) -> None:
        """测试非结构化数据分类规则。"""
        rule = StorageRule(
            category=DataCategory.UNSTRUCTURED,
            name="非结构化数据",
            storage_form="文件",
            locator="data/objects/{sha256_prefix}/{sha256}",
            scope=("objects",),
            fields=(
                StorageField(name="sha256", data_type="TEXT", required=True),
                StorageField(name="mime_type", data_type="TEXT", required=True),
                StorageField(name="storage_path", data_type="TEXT", required=True),
                StorageField(name="size_bytes", data_type="INTEGER", required=True),
                StorageField(name="created_at", data_type="TEXT", required=True),
            ),
        )
        assert rule.category == DataCategory.UNSTRUCTURED
        assert len(rule.fields) == 5
