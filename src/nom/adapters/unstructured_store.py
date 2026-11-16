"""适配器：非结构化数据落盘（F-DATA-04）。

按 config/data-classification.yaml 中 unstructured 分类的字段定义，
把二进制内容写入 <data_dir>/objects 目录，并在 objects 表中记录元信息：
- id：对象主键
- sha256：内容摘要，用于完整性校验
- mime_type：媒体类型
- storage_path：相对数据目录的 ASCII 路径
- size_bytes：字节数
- created_at：落盘时间，UTC ISO 8601

单写者约束：所有写操作经应用层队列串行化，本适配器不引入并发。
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

__all__ = ["UnstructuredObject", "UnstructuredObjectStore"]

_LOGGER = logging.getLogger("nom.adapters.unstructured_store")

#: 允许的 ASCII 路径字符集（C-DATA-17/18/19）
_ASCII_PATH_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-/")


@dataclass(frozen=True, slots=True)
class UnstructuredObject:
    """非结构化数据对象（不可变值对象）。

    所有字段均为必填，对应 config/data-classification.yaml 中
    unstructured 分类的字段定义。
    """

    id: str
    sha256: str
    mime_type: str
    storage_path: str
    size_bytes: int
    created_at: str

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("对象 id 不能为空")
        if not self.sha256.strip():
            raise ValueError("sha256 不能为空")
        if len(self.sha256) != 64:
            raise ValueError(f"sha256 长度必须为 64，当前为 {len(self.sha256)}")
        if not self.mime_type.strip():
            raise ValueError("mime_type 不能为空")
        if not self.storage_path.strip():
            raise ValueError("storage_path 不能为空")
        if not all(c in _ASCII_PATH_CHARS for c in self.storage_path):
            raise ValueError(f"storage_path 含非 ASCII 字符：{self.storage_path!r}")
        if self.size_bytes < 0:
            raise ValueError(f"size_bytes 不能为负：{self.size_bytes}")


class UnstructuredObjectStore:
    """非结构化数据对象存储。

    职责：
    1. 创建并管理 <data_dir>/objects 目录
    2. 计算内容 sha256 摘要
    3. 识别 mime_type
    4. 生成 storage_path（按 sha256 前 4 位分目录，避免单目录文件过多）
    5. 记录 size_bytes

    写操作必须经应用层队列串行化；本类不处理并发。
    """

    def __init__(self, *, data_dir: Path, objects_dir: Path | None = None) -> None:
        self._data_dir = data_dir
        self._objects_dir = objects_dir if objects_dir is not None else data_dir / "objects"

    def ensure_directory(self) -> None:
        """确保 objects 目录存在（幂等）。"""
        self._objects_dir.mkdir(parents=True, exist_ok=True)

    def store(self, *, content: bytes, object_id: str, created_at: str) -> UnstructuredObject:
        """存储非结构化数据对象。

        Args:
            content: 二进制内容。
            object_id: 对象主键。
            created_at: 落盘时间，UTC ISO 8601。

        Returns:
            存储后的对象元信息。

        Raises:
            ValueError: 参数非法。
            OSError: 文件写入失败。
        """
        self.ensure_directory()

        sha256 = hashlib.sha256(content).hexdigest()
        mime_type = self._detect_mime_type(content)
        storage_path = self._derive_storage_path(sha256)
        size_bytes = len(content)

        target_path = self._objects_dir / storage_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(content)

        _LOGGER.info(
            "非结构化数据已落盘：id=%s sha256=%s path=%s size=%d",
            object_id,
            sha256,
            storage_path,
            size_bytes,
        )

        return UnstructuredObject(
            id=object_id,
            sha256=sha256,
            mime_type=mime_type,
            storage_path=storage_path,
            size_bytes=size_bytes,
            created_at=created_at,
        )

    def read(self, *, storage_path: str) -> bytes:
        """读取非结构化数据对象。

        Args:
            storage_path: 相对 <data_dir>/objects 的路径。

        Returns:
            二进制内容。

        Raises:
            FileNotFoundError: 文件不存在。
        """
        target_path = self._objects_dir / storage_path
        if not target_path.is_file():
            raise FileNotFoundError(f"非结构化数据文件不存在：{storage_path}")
        return target_path.read_bytes()

    def exists(self, *, sha256: str) -> bool:
        """按 sha256 判断对象是否已存在（幂等写入）。"""
        storage_path = self._derive_storage_path(sha256)
        target_path = self._objects_dir / storage_path
        return target_path.is_file()

    @staticmethod
    def _detect_mime_type(content: bytes) -> str:
        """识别媒体类型。

        按内容前 512 字节的 magic number 推断；无法识别时回退
        application/octet-stream。
        """
        if not content:
            return "application/octet-stream"
        # 按内容推断（magic number）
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
        """按 sha256 前 4 位分目录，避免单目录文件过多。

        格式：<sha256[0:2]>/<sha256[2:4]>/<sha256>
        """
        return f"{sha256[0:2]}/{sha256[2:4]}/{sha256}"

    def list_objects(self) -> list[str]:
        """列出 objects 目录下所有存储路径（用于核验）。"""
        if not self._objects_dir.is_dir():
            return []
        return sorted(
            str(path.relative_to(self._objects_dir)).replace("\\", "/")
            for path in self._objects_dir.rglob("*")
            if path.is_file()
        )
