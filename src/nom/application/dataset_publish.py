"""数据集发布规则（D-08、ADR-0007 §6）。

纯函数：只做命名、校验与版本判断，不读文件、不复制文件。
"""

from __future__ import annotations

import re

__all__ = [
    "SUPPORTED_SCHEMA_MAJOR",
    "validate_equipment_id",
    "target_parquet_name",
    "schema_major",
    "ensure_supported_schema",
]

#: 发布器支持的最大 schema 主版本，须与读取侧保持一致。
SUPPORTED_SCHEMA_MAJOR = 1

#: 设备 ID 同时用作文件名，禁止路径分隔符与非 ASCII 字符（C-DATA-17）。
_EQUIPMENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_equipment_id(value: str) -> str:
    """校验设备 ID 可安全用作 ASCII 文件名。"""
    if not isinstance(value, str) or not _EQUIPMENT_ID_PATTERN.fullmatch(value):
        raise ValueError(
            f"非法 equipment_id: {value!r}；"
            "仅允许 ASCII 字母数字开头，后续可含 . _ -，长度 1~64"
        )
    return value


def target_parquet_name(equipment_id: str) -> str:
    """返回运行侧文件名 ``<equipment_id>.parquet``。"""
    return f"{validate_equipment_id(equipment_id)}.parquet"


def schema_major(version: str) -> int:
    """取 schema 版本主版本号；格式非法直接失败。"""
    try:
        return int(str(version).split(".", 1)[0])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"非法 schema_version: {version!r}") from exc


def ensure_supported_schema(
    version: str,
    supported_major: int = SUPPORTED_SCHEMA_MAJOR,
) -> None:
    """MAJOR 高于程序支持时拒绝发布，不做静默降级。"""
    major = schema_major(version)
    if major > supported_major:
        raise ValueError(
            f"schema_version {version} 高于程序支持的主版本 {supported_major}，拒绝发布"
        )