"""非结构化数据落盘适配器测试（F-DATA-04）。"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from nom.adapters.unstructured_store import UnstructuredObject, UnstructuredObjectStore

pytestmark = pytest.mark.unit


def _valid_content() -> bytes:
    return b"test content for unstructured data"


def test_store_creates_directory_and_returns_object(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    obj = store.store(
        content=_valid_content(),
        object_id="obj-001",
        created_at="2026-11-07T00:00:00Z",
    )

    assert obj.id == "obj-001"
    assert obj.sha256 == hashlib.sha256(_valid_content()).hexdigest()
    assert obj.mime_type == "application/octet-stream"
    assert obj.size_bytes == len(_valid_content())
    assert obj.created_at == "2026-11-07T00:00:00Z"

    storage_path = obj.storage_path
    expected_path = f"{obj.sha256[0:2]}/{obj.sha256[2:4]}/{obj.sha256}"
    assert storage_path == expected_path

    target_path = tmp_path / "objects" / storage_path
    assert target_path.is_file()
    assert target_path.read_bytes() == _valid_content()


def test_store_detects_jpeg_mime_type(tmp_path: Path) -> None:
    jpeg_content = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"
    store = UnstructuredObjectStore(data_dir=tmp_path)
    obj = store.store(
        content=jpeg_content,
        object_id="obj-jpeg",
        created_at="2026-11-07T00:00:00Z",
    )
    assert obj.mime_type == "image/jpeg"


def test_store_detects_png_mime_type(tmp_path: Path) -> None:
    png_content = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    store = UnstructuredObjectStore(data_dir=tmp_path)
    obj = store.store(
        content=png_content,
        object_id="obj-png",
        created_at="2026-11-07T00:00:00Z",
    )
    assert obj.mime_type == "image/png"


def test_store_detects_pdf_mime_type(tmp_path: Path) -> None:
    pdf_content = b"%PDF-1.4\n1 0 obj"
    store = UnstructuredObjectStore(data_dir=tmp_path)
    obj = store.store(
        content=pdf_content,
        object_id="obj-pdf",
        created_at="2026-11-07T00:00:00Z",
    )
    assert obj.mime_type == "application/pdf"


def test_store_rejects_empty_id(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    with pytest.raises(ValueError, match="id 不能为空"):
        store.store(
            content=_valid_content(),
            object_id="",
            created_at="2026-11-07T00:00:00Z",
        )


def test_store_rejects_invalid_sha256_length(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    with pytest.raises(ValueError, match="sha256 长度必须为 64"):
        # 直接构造非法对象验证校验逻辑
        UnstructuredObject(
            id="x",
            sha256="short",
            mime_type="text/plain",
            storage_path="ab/cd/abcdef",
            size_bytes=1,
            created_at="2026-11-07T00:00:00Z",
        )


def test_store_rejects_non_ascii_storage_path(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    with pytest.raises(ValueError, match="storage_path 含非 ASCII 字符"):
        UnstructuredObject(
            id="x",
            sha256="a" * 64,
            mime_type="text/plain",
            storage_path="中文路径",
            size_bytes=1,
            created_at="2026-11-07T00:00:00Z",
        )


def test_read_returns_content(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    obj = store.store(
        content=_valid_content(),
        object_id="obj-001",
        created_at="2026-11-07T00:00:00Z",
    )

    content = store.read(storage_path=obj.storage_path)
    assert content == _valid_content()


def test_read_raises_file_not_found(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    with pytest.raises(FileNotFoundError):
        store.read(storage_path="nonexistent/path/file")


def test_exists_returns_true_for_existing_sha256(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    obj = store.store(
        content=_valid_content(),
        object_id="obj-001",
        created_at="2026-11-07T00:00:00Z",
    )

    assert store.exists(sha256=obj.sha256) is True


def test_exists_returns_false_for_missing_sha256(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    assert store.exists(sha256="a" * 64) is False


def test_list_objects_returns_paths(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    obj = store.store(
        content=_valid_content(),
        object_id="obj-001",
        created_at="2026-11-07T00:00:00Z",
    )

    paths = store.list_objects()
    assert obj.storage_path in paths


def test_list_objects_returns_empty_when_dir_not_exist(tmp_path: Path) -> None:
    store = UnstructuredObjectStore(data_dir=tmp_path)
    assert store.list_objects() == []


def test_store_rejects_negative_size(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="size_bytes 不能为负"):
        UnstructuredObject(
            id="x",
            sha256="a" * 64,
            mime_type="text/plain",
            storage_path="ab/cd/abcdef",
            size_bytes=-1,
            created_at="2026-11-07T00:00:00Z",
        )
