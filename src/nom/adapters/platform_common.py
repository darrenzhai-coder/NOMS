"""平台适配器的共用纯函数。

这里的函数只处理纯文本/纯数据，不感知当前操作系统，因此可以直接单元测试。
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "MountEntry",
    "is_case_insensitive_fs_type",
    "is_network_fs_type",
    "normalize_arch",
    "parse_mounts",
]

# /proc/mounts 中视为网络文件系统的类型（C-DATA-16 禁止 WAL）。
_NETWORK_FS_TYPES: frozenset[str] = frozenset(
    {
        "nfs",
        "nfs4",
        "cifs",
        "smb3",
        "smbfs",
        "fuse.sshfs",
        "sshfs",
        "9p",
        "ceph",
        "glusterfs",
        "afs",
        "davfs",
    }
)

# 常见的大小写不敏感文件系统类型。
_CASE_INSENSITIVE_FS_TYPES: frozenset[str] = frozenset(
    {
        "vfat",
        "msdos",
        "fat",
        "exfat",
        "ntfs",
        "ntfs3",
        "fuseblk",
    }
)


@dataclass(frozen=True, slots=True)
class MountEntry:
    """一行 ``/proc/mounts`` 记录。"""

    device: str
    mount_point: str
    fs_type: str
    options: str


def normalize_arch(raw: str) -> str:
    """把 ``platform.machine()`` 的原始值归一化为 ``x86_64`` / ``aarch64``。"""
    value = raw.strip().lower()
    if value in {"x86_64", "amd64", "x64", "i686", "i386"}:
        return "x86_64"
    if value in {"aarch64", "arm64"}:
        return "aarch64"
    return value


def parse_mounts(text: str) -> list[MountEntry]:
    """解析 ``/proc/mounts`` 文本，跳过格式不合法的行。

    挂载点中的空格在 ``/proc/mounts`` 中以 ``\\040`` 转义，这里还原为空格。
    """
    entries: list[MountEntry] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        device, mount_point, fs_type, options = parts[0], parts[1], parts[2], parts[3]
        entries.append(
            MountEntry(
                device=device,
                mount_point=mount_point.replace("\\040", " "),
                fs_type=fs_type.lower(),
                options=options,
            )
        )
    return entries


def is_network_fs_type(fs_type: str) -> bool:
    """判断文件系统类型是否属于网络文件系统。"""
    return fs_type.strip().lower() in _NETWORK_FS_TYPES


def is_case_insensitive_fs_type(fs_type: str) -> bool:
    """判断文件系统类型是否通常不区分大小写。"""
    return fs_type.strip().lower() in _CASE_INSENSITIVE_FS_TYPES
