"""只读环境探测（供 ``--check`` 与 ``/api/health`` 共用）。

所有探测**不得**写入文件、创建目录、修改数据库或启动后台任务（C-ARCH-16）。
数据库以 ``mode=ro`` 只读 URI 打开；端口探测只做一次 bind 后立即关闭。
"""

from __future__ import annotations

import os
import shutil
import socket
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from nom.ports.platform import Platform

__all__ = [
    "GLIBC_MINIMUM",
    "MIN_FREE_BYTES",
    "ProbeResult",
    "check_case_sensitivity",
    "check_db",
    "check_disk_space",
    "check_glibc",
    "check_locale",
    "check_network_fs",
    "check_port",
    "check_writable",
    "directory_usage_bytes",
    "find_free_port",
]

# glibc 构建基线（TBD-08 已确认：≥ 2.28）
GLIBC_MINIMUM = (2, 28, 0)

# 数据目录最低剩余空间（低于此值判失败，C-OBS-02 的 disk_space 子项）
MIN_FREE_BYTES = 512 * 1024 * 1024

_MIB = 1024 * 1024


@dataclass(frozen=True, slots=True)
class ProbeResult:
    """单个探测项结果。"""

    name: str
    ok: bool
    detail: str


def check_writable(path: Path) -> ProbeResult:
    """检查目录是否存在且当前用户可写（``os.access`` 不产生副作用）。"""
    if not path.exists():
        return ProbeResult("data_dir", False, f"数据目录不存在：{path}")
    if not path.is_dir():
        return ProbeResult("data_dir", False, f"数据目录不是目录：{path}")
    if not os.access(path, os.W_OK | os.X_OK):
        return ProbeResult("data_dir", False, f"数据目录不可写：{path}")
    return ProbeResult("data_dir", True, str(path))


def check_disk_space(path: Path, minimum_free: int = MIN_FREE_BYTES) -> ProbeResult:
    """检查磁盘剩余空间是否高于阈值。"""
    try:
        usage = shutil.disk_usage(path)
    except OSError as exc:
        return ProbeResult("disk_space", False, f"无法读取磁盘空间：{exc}")
    free_mib = usage.free // _MIB
    if usage.free < minimum_free:
        required = minimum_free // _MIB
        return ProbeResult("disk_space", False, f"剩余 {free_mib} MiB，低于阈值 {required} MiB")
    return ProbeResult("disk_space", True, f"剩余 {free_mib} MiB")


def check_network_fs(platform: Platform, path: Path) -> ProbeResult:
    """检查数据目录是否位于网络文件系统（C-DATA-16）。"""
    if platform.is_network_fs(path):
        return ProbeResult("fs_type", False, "数据目录位于网络文件系统，WAL 不安全")
    return ProbeResult("fs_type", True, "本地文件系统")


def check_db(
    db_path: Path,
    expected: str | None = None,
    is_known: Callable[[str], bool] | None = None,
) -> ProbeResult:
    """只读检查数据库文件与 schema 版本；文件不存在视为待初始化。

    ``expected`` 为迁移脚本 head；给出时校验是否存在待执行迁移。
    ``is_known`` 用于区分"落后于程序"与"高于程序"：后者必须拒绝启动
    （C-DATA-09），不能误报成"存在待执行迁移"。
    """
    if not db_path.exists():
        return ProbeResult("db", True, "数据库未初始化，首次正常启动时创建")
    try:
        uri = f"file:{db_path.as_posix()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            user_version = connection.execute("PRAGMA user_version").fetchone()
            has_alembic = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='alembic_version'"
            ).fetchone()
            revision = (
                connection.execute("SELECT version_num FROM alembic_version").fetchone()
                if has_alembic
                else None
            )
        finally:
            connection.close()
    except sqlite3.Error as exc:
        return ProbeResult("db", False, f"数据库不可读：{exc}")
    version_text = str(user_version[0]) if user_version else "未知"
    revision_text = str(revision[0]) if revision else "无迁移记录"
    if revision is not None and is_known is not None:
        current = str(revision[0])
        if not is_known(current):
            return ProbeResult(
                "db",
                False,
                f"数据库版本 {current} 高于当前程序支持的版本，请升级程序或恢复备份",
            )
    if expected is not None:
        if revision is None:
            return ProbeResult("db", False, f"数据库缺少迁移记录，目标版本 {expected}")
        if str(revision[0]) != expected:
            return ProbeResult("db", False, f"存在待执行迁移：当前 {revision[0]}，目标 {expected}")
    return ProbeResult("db", True, f"user_version={version_text}，迁移版本={revision_text}")


def check_port(host: str, port: int) -> ProbeResult:
    """检查监听地址可绑定性；用于 ``--check``，不写入任何状态。"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1.0)
            sock.bind((host, port))
    except OSError as exc:
        return ProbeResult("port", False, f"{host}:{port} 不可绑定：{exc}")
    return ProbeResult("port", True, f"{host}:{port} 可绑定")


def find_free_port(host: str, start: int, attempts: int = 20) -> int | None:
    """从 ``start`` 起向后寻找可绑定端口；找不到返回 ``None``（C-ARCH-20 桌面漂移）。"""
    for candidate in range(start, min(start + attempts, 65536)):
        if check_port(host, candidate).ok:
            return candidate
    return None


def check_locale(platform: Platform) -> ProbeResult:
    """检查 locale 是否可安全处理 UTF-8。"""
    if platform.locale_is_utf8():
        return ProbeResult("locale", True, "UTF-8")
    return ProbeResult("locale", False, "locale 非 UTF-8（如 LANG=C），中文与路径可能乱码")


def check_glibc(platform: Platform, minimum: tuple[int, int, int] = GLIBC_MINIMUM) -> ProbeResult:
    """检查运行时 glibc 是否不低于构建基线。"""
    version = platform.glibc_version()
    if version is None:
        return ProbeResult("glibc", True, "非 glibc 平台（Windows）")
    text = ".".join(str(part) for part in version)
    if version < minimum:
        required = ".".join(str(part) for part in minimum)
        return ProbeResult("glibc", False, f"运行时 glibc {text} 低于基线 {required}")
    return ProbeResult("glibc", True, text)


def check_case_sensitivity(platform: Platform, path: Path) -> ProbeResult:
    """记录文件系统大小写敏感性（仅信息项，不判失败）。"""
    sensitive = platform.is_case_sensitive_fs(path)
    text = "大小写敏感" if sensitive else "大小写不敏感"
    return ProbeResult("case_sensitivity", True, f"{text}：{path}")


def directory_usage_bytes(path: Path) -> int:
    """统计目录实际占用（只读；无权限项跳过）。"""
    if not path.exists():
        return 0
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total
