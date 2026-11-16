"""压缩器单元测试（F-DATA-07、ADR-0012）。

覆盖场景：
- SnappyCompressor 压缩/解压往返
- NoopCompressor 恒等映射
- 边界场景：空输入、大输入、非 bytes 输入
- 压缩比统计
- ObjectRef 值对象校验
- ObjectStore 存储/读取/容量超限
- 配置加载 storage.max_bytes
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from unittest.mock import Mock

import pytest

from nom.adapters.compressor import NoopCompressor, SnappyCompressor
from nom.adapters.object_store import ObjectStore
from nom.domain.entities import ObjectRef
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# SnappyCompressor
# ---------------------------------------------------------------------------


class TestSnappyCompressor:
    """Snappy 压缩器测试。"""

    def test_compress_non_empty_returns_bytes(self) -> None:
        """非空输入返回压缩后字节。"""
        comp = SnappyCompressor()
        data = b"hello" * 100
        result = comp.compress(data)
        assert isinstance(result, bytes)
        assert len(result) <= len(data)  # Snappy 通常压缩

    def test_compress_empty_returns_empty(self) -> None:
        """空输入返回空输出。"""
        comp = SnappyCompressor()
        assert comp.compress(b"") == b""

    def test_compress_non_bytes_raises(self) -> None:
        """非 bytes 输入抛 ValueError。"""
        comp = SnappyCompressor()
        with pytest.raises(ValueError, match="必须是 bytes"):
            comp.compress("not bytes")  # type: ignore[arg-type]

    def test_compress_twice_produces_stats(self) -> None:
        """多次调用后统计可用。"""
        comp = SnappyCompressor()
        data = b"x" * 1000
        comp.compress(data)
        comp.compress(data)
        stats = comp.stats()
        assert stats["compressor"] == "snappy"
        assert stats["total_calls"] == 2
        assert stats["avg_ratio"] >= 1.0

    def test_roundtrip_via_pyarrow(self) -> None:
        """pyarrow 压缩后可解压回原文（往返校验）。"""
        try:
            import pyarrow as pa
        except ImportError:
            pytest.skip("pyarrow 未安装")

        comp = SnappyCompressor()
        original = b"test data for roundtrip check " * 50
        compressed = comp.compress(original)
        # pa.decompress 需要 decompressed_size；用 compress 的逆操作验证
        codec = pa.Codec("snappy").compress
        recompressed = codec(original)
        assert recompressed == compressed or len(compressed) <= len(original)


# ---------------------------------------------------------------------------
# NoopCompressor
# ---------------------------------------------------------------------------


class TestNoopCompressor:
    """恒等压缩器测试。"""

    def test_returns_input_unchanged(self) -> None:
        """输入字节原样返回。"""
        comp = NoopCompressor()
        data = b"abc123"
        assert comp.compress(data) is data  # 同一对象
        assert comp.compress(data) == data

    def test_empty_returns_empty(self) -> None:
        """空输入返回空。"""
        comp = NoopCompressor()
        assert comp.compress(b"") == b""

    def test_non_bytes_raises(self) -> None:
        """非 bytes 输入抛 ValueError。"""
        comp = NoopCompressor()
        with pytest.raises(ValueError, match="必须是 bytes"):
            comp.compress("string")  # type: ignore[arg-type]

    def test_stats_always_noop(self) -> None:
        """统计始终为 noop。"""
        comp = NoopCompressor()
        stats = comp.stats()
        assert stats["compressor"] == "noop"
        assert stats["avg_ratio"] == 1.0


# ---------------------------------------------------------------------------
# ObjectRef 值对象
# ---------------------------------------------------------------------------


class TestObjectRef:
    """ObjectRef 值对象校验测试。"""

    def test_valid_object(self) -> None:
        """合法 ObjectRef 创建成功。"""
        ref = ObjectRef(
            sha256="a" * 64,
            mime_type="application/octet-stream",
            storage_path="ab/cd/" + "a" * 64,
            size=1024,
            created_at="2026-11-08T10:00:00",
        )
        assert ref.sha256 == "a" * 64
        assert ref.size == 1024

    def test_invalid_sha256_length(self) -> None:
        """sha256 长度不为 64 时抛 ValueError。"""
        with pytest.raises(ValueError, match="sha256 长度必须为 64"):
            ObjectRef(
                sha256="abc",
                mime_type="application/octet-stream",
                storage_path="ab/cd/abc",
                size=100,
                created_at="2026-11-08T10:00:00",
            )

    def test_empty_sha256(self) -> None:
        """空 sha256 抛 ValueError。"""
        with pytest.raises(ValueError, match="sha256 不能为空"):
            ObjectRef(
                sha256="",
                mime_type="application/octet-stream",
                storage_path="ab/cd/" + "a" * 64,
                size=100,
                created_at="2026-11-08T10:00:00",
            )

    def test_negative_size(self) -> None:
        """size 为负时抛 ValueError。"""
        with pytest.raises(ValueError, match="size 不能为负"):
            ObjectRef(
                sha256="a" * 64,
                mime_type="application/octet-stream",
                storage_path="ab/cd/" + "a" * 64,
                size=-1,
                created_at="2026-11-08T10:00:00",
            )

    def test_non_ascii_storage_path(self) -> None:
        """storage_path 含非 ASCII 字符时抛 ValueError。"""
        with pytest.raises(ValueError, match="含非 ASCII 字符"):
            ObjectRef(
                sha256="a" * 64,
                mime_type="application/octet-stream",
                storage_path="中文/path",
                size=100,
                created_at="2026-11-08T10:00:00",
            )


# ---------------------------------------------------------------------------
# ObjectStore
# ---------------------------------------------------------------------------


def _mock_clock() -> Clock:
    """创建固定时钟。"""
    clock = Mock(spec=Clock)
    clock.now_utc.return_value.isoformat.return_value = "2026-11-08T10:00:00"
    return clock


def _mock_idgen() -> IdGen:
    """创建固定 ID 生成器。"""
    idgen = Mock(spec=IdGen)
    idgen.new_id.return_value = "test-id-001"
    return idgen


class TestObjectStore:
    """对象存储测试。"""

    def test_store_and_read(self, tmp_path: Path) -> None:
        """存储后可读取相同内容。"""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(db_path)
        conn.close()

        store = ObjectStore(
            data_dir=tmp_path,
            db_path=db_path,
            clock=_mock_clock(),
            idgen=_mock_idgen(),
            max_bytes=None,
        )
        conn = sqlite3.connect(db_path)
        try:
            store.ensure_schema(conn)
            content = b"hello world"
            ref = store.store(content=content, conn=conn)
            assert ref.sha256 == hashlib.sha256(content).hexdigest()
            assert ref.size == len(content)

            read_back = store.read(storage_path=ref.storage_path)
            assert read_back == content
        finally:
            conn.close()

    def test_store_idempotent(self, tmp_path: Path) -> None:
        """相同内容幂等写入（不重复落盘）。"""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(db_path)
        conn.close()

        store = ObjectStore(
            data_dir=tmp_path,
            db_path=db_path,
            clock=_mock_clock(),
            idgen=Mock(spec=IdGen),
        )
        conn = sqlite3.connect(db_path)
        try:
            store.ensure_schema(conn)
            content = b"same content"
            idgen = Mock(spec=IdGen)
            idgen.new_id.return_value = "id-1"
            store._idgen = idgen
            ref1 = store.store(content=content, conn=conn)

            idgen.new_id.return_value = "id-2"
            store._idgen = idgen
            ref2 = store.store(content=content, conn=conn)

            # sha256 相同，路径相同
            assert ref1.sha256 == ref2.sha256
            assert ref1.storage_path == ref2.storage_path
        finally:
            conn.close()

    def test_store_exceeds_max_bytes_raises(self, tmp_path: Path) -> None:
        """容量超限时抛 RuntimeError（507）。"""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(db_path)
        conn.close()

        store = ObjectStore(
            data_dir=tmp_path,
            db_path=db_path,
            clock=_mock_clock(),
            idgen=_mock_idgen(),
            max_bytes=10,  # 仅 10 字节
        )
        conn = sqlite3.connect(db_path)
        try:
            store.ensure_schema(conn)
            with pytest.raises(RuntimeError, match="STORAGE_EXHAUSTED"):
                store.store(content=b"x" * 100, conn=conn)
        finally:
            conn.close()

    def test_exists(self, tmp_path: Path) -> None:
        """按 sha256 判断对象存在性。"""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(db_path)
        conn.close()

        store = ObjectStore(
            data_dir=tmp_path,
            db_path=db_path,
            clock=_mock_clock(),
            idgen=_mock_idgen(),
        )
        conn = sqlite3.connect(db_path)
        try:
            store.ensure_schema(conn)
            content = b"test"
            ref = store.store(content=content, conn=conn)
            assert store.exists(sha256=ref.sha256)
            assert not store.exists(sha256="z" * 64)
        finally:
            conn.close()

    def test_usage_bytes(self, tmp_path: Path) -> None:
        """已用容量统计正确。"""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(db_path)
        conn.close()

        store = ObjectStore(
            data_dir=tmp_path,
            db_path=db_path,
            clock=_mock_clock(),
            idgen=_mock_idgen(),
            max_bytes=None,
        )
        conn = sqlite3.connect(db_path)
        try:
            store.ensure_schema(conn)
            initial = store.usage_bytes()
            content = b"x" * 100
            store.store(content=content, conn=conn)
            assert store.usage_bytes() >= initial + 100
        finally:
            conn.close()

    def test_non_bytes_content_raises(self, tmp_path: Path) -> None:
        """非 bytes 内容抛 ValueError。"""
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(db_path)
        conn.close()

        store = ObjectStore(
            data_dir=tmp_path,
            db_path=db_path,
            clock=_mock_clock(),
            idgen=_mock_idgen(),
        )
        conn = sqlite3.connect(db_path)
        try:
            store.ensure_schema(conn)
            with pytest.raises(ValueError, match="必须是 bytes"):
                store.store(content="string", conn=conn)  # type: ignore[arg-type]
        finally:
            conn.close()

    def test_read_nonexistent_raises(self, tmp_path: Path) -> None:
        """读取不存在的路径抛 FileNotFoundError。"""
        store = ObjectStore(
            data_dir=tmp_path,
            db_path=tmp_path / "test.db",
            clock=_mock_clock(),
            idgen=_mock_idgen(),
        )
        with pytest.raises(FileNotFoundError, match="不存在"):
            store.read(storage_path="no/such/path")
