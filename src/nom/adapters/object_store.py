"""对象存储适配器（F-DATA-07、ADR-0012）。

非结构化数据落盘到 ``<data_dir>/objects/{sha256_prefix}/{sha256}``，
元数据存入 ``objects`` 表。
"""

from __future__ import annotations

import hashlib
import logging
import sqlite3
from pathlib import Path

from nom.domain.entities import ObjectRef
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen

__all__ = ["ObjectStore", "create_object_store"]

_LOGGER = logging.getLogger("nom.adapters.object_store")

# 对象存储目录前缀
_OBJECTS_DIR_NAME = "objects"


class ObjectStore:
    """非结构化数据对象存储。

    职责：
    1. 创建并管理 ``<data_dir>/objects`` 目录
    2. 计算内容 sha256 摘要
    3. 识别 mime_type
    4. 生成 storage_path（按 sha256 前 4 位分目录）
    5. 记录元数据到 ``objects`` 表

    写操作必须经应用层队列串行化；本类不处理并发。
    """

    __slots__ = (
        "_data_dir",
        "_objects_dir",
        "_db_path",
        "_clock",
        "_idgen",
        "_max_bytes",
        "_current_bytes",
    )

    def __init__(
        self,
        *,
        data_dir: Path,
        db_path: Path,
        clock: Clock,
        idgen: IdGen,
        max_bytes: int | None = None,
    ) -> None:
        """初始化对象存储。

        Args:
            data_dir: 数据根目录。
            db_path: SQLite 数据库路径。
            clock: 时钟端口。
            idgen: 标识生成端口。
            max_bytes: 存储容量上限（字节），None 表示无限制。
        """
        self._data_dir = data_dir
        self._objects_dir = data_dir / _OBJECTS_DIR_NAME
        self._db_path = db_path
        self._clock = clock
        self._idgen = idgen
        self._max_bytes = max_bytes
        self._current_bytes = 0

    def ensure_directory(self) -> None:
        """确保 objects 目录存在（幂等），并初始化容量计数。"""
        self._objects_dir.mkdir(parents=True, exist_ok=True)
        self._current_bytes = self._compute_current_usage()

    def ensure_schema(self, conn: sqlite3.Connection) -> None:
        """确保 objects 表存在（幂等）。

        应在单写者线程中调用。
        """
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

    def store(
        self,
        *,
        content: bytes,
        mime_type: str | None = None,
        conn: sqlite3.Connection,
    ) -> ObjectRef:
        """存储非结构化数据对象。

        Args:
            content: 二进制内容。
            mime_type: 显式指定的媒体类型，为 None 时自动推断。
            conn: 数据库连接（由单写者队列提供）。

        Returns:
            存储后的对象引用。

        Raises:
            ValueError: 参数非法。
            RuntimeError: 存储容量超限（507）。
            OSError: 文件写入失败。
        """
        if not isinstance(content, bytes):
            raise ValueError(f"content 必须是 bytes，实际为 {type(content).__name__}")

        # 容量检查
        if self._max_bytes is not None:
            new_usage = self._current_bytes + len(content)
            if new_usage > self._max_bytes:
                _LOGGER.error(
                    "存储容量超限：当前 %d 字节 + 新增 %d 字节 > 上限 %d 字节",
                    self._current_bytes,
                    len(content),
                    self._max_bytes,
                )
                raise RuntimeError("STORAGE_EXHAUSTED")

        self.ensure_directory()

        sha256 = hashlib.sha256(content).hexdigest()
        detected_mime = mime_type or self._detect_mime_type(content)
        storage_path = self._derive_storage_path(sha256)
        size_bytes = len(content)
        created_at = self._clock.now_utc().isoformat()

        # 幂等写入：已存在则跳过文件写入
        target_path = self._objects_dir / storage_path
        is_new = not target_path.exists()
        if is_new:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(content)

        # 元数据入库（UPSERT）
        object_id = self._idgen.new_id()
        conn.execute(
            """
            INSERT INTO objects (id, sha256, mime_type, storage_path, size_bytes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(sha256) DO UPDATE SET
                mime_type = excluded.mime_type,
                storage_path = excluded.storage_path,
                size_bytes = excluded.size_bytes
            """,
            (object_id, sha256, detected_mime, storage_path, size_bytes, created_at),
        )

        # 更新容量计数（仅新增部分）
        if is_new:
            self._current_bytes += size_bytes

        _LOGGER.info(
            "对象已存储：sha256=%s path=%s size=%d mime=%s",
            sha256,
            storage_path,
            size_bytes,
            detected_mime,
        )

        return ObjectRef(
            sha256=sha256,
            mime_type=detected_mime,
            storage_path=storage_path,
            size=size_bytes,
            created_at=created_at,
        )

    def read(self, *, storage_path: str) -> bytes:
        """读取非结构化数据对象。"""
        target_path = self._objects_dir / storage_path
        if not target_path.is_file():
            raise FileNotFoundError(f"对象文件不存在：{storage_path}")
        return target_path.read_bytes()

    def exists(self, *, sha256: str) -> bool:
        """按 sha256 判断对象是否已存在。"""
        storage_path = self._derive_storage_path(sha256)
        return (self._objects_dir / storage_path).is_file()

    def usage_bytes(self) -> int:
        """返回当前已用存储容量（字节）。"""
        return self._current_bytes

    def max_bytes(self) -> int | None:
        """返回存储容量上限（字节），None 表示无限制。"""
        return self._max_bytes

    def _compute_current_usage(self) -> int:
        """计算 objects 目录当前已用容量。"""
        if not self._objects_dir.is_dir():
            return 0
        total = 0
        for path in self._objects_dir.rglob("*"):
            if path.is_file():
                total += path.stat().st_size
        return total

    @staticmethod
    def _detect_mime_type(content: bytes) -> str:
        """识别媒体类型（magic number）。"""
        if not content:
            return "application/octet-stream"
        if content[:2] == b"\xff\xd8":
            return "image/jpeg"
        if content[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            return "image/webp"
        if content[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        if content[:4] == b"%PDF":
            return "application/pdf"
        if content[:4] == b"PK\x03\x04":
            return "application/zip"
        return "application/octet-stream"

    @staticmethod
    def _derive_storage_path(sha256: str) -> str:
        """按 sha256 前 4 位分目录。"""
        return f"{sha256[0:2]}/{sha256[2:4]}/{sha256}"


def create_object_store(
    *,
    data_dir: Path,
    db_path: Path,
    clock: Clock,
    idgen: IdGen,
    max_bytes: int | None = None,
) -> ObjectStore:
    """创建对象存储实例。"""
    return ObjectStore(
        data_dir=data_dir,
        db_path=db_path,
        clock=clock,
        idgen=idgen,
        max_bytes=max_bytes,
    )
