"""平台公共纯函数的单元测试。"""

from __future__ import annotations

import pytest

from nom.adapters.platform_common import (
    is_case_insensitive_fs_type,
    is_network_fs_type,
    normalize_arch,
    parse_mounts,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("AMD64", "x86_64"),
        ("x86_64", "x86_64"),
        ("x64", "x86_64"),
        ("arm64", "aarch64"),
        ("AArch64", "aarch64"),
        ("riscv64", "riscv64"),
        ("  ", ""),
    ],
)
def test_normalize_arch(raw: str, expected: str) -> None:
    assert normalize_arch(raw) == expected


def test_parse_mounts_skips_malformed_lines() -> None:
    text = "\n".join(
        [
            "/dev/sda1 / ext4 rw,relatime 0 0",
            "",
            "too-few columns",
            "/dev/sdb1 /mnt/my\\040disk vfat rw 0 0",
        ]
    )
    entries = parse_mounts(text)
    assert len(entries) == 2
    assert entries[0].fs_type == "ext4"
    assert entries[1].mount_point == "/mnt/my disk"


def test_parse_mounts_normalizes_fs_type_case() -> None:
    entries = parse_mounts("srv:/e /data NFS4 rw 0 0")
    assert entries[0].fs_type == "nfs4"
    assert is_network_fs_type(entries[0].fs_type)


@pytest.mark.parametrize(
    ("fs_type", "expected"),
    [
        ("nfs", True),
        ("cifs", True),
        ("fuse.sshfs", True),
        ("ext4", False),
        ("xfs", False),
        ("", False),
    ],
)
def test_is_network_fs_type(fs_type: str, expected: bool) -> None:
    assert is_network_fs_type(fs_type) is expected


@pytest.mark.parametrize(
    ("fs_type", "expected"),
    [
        ("vfat", True),
        ("NTFS3", True),
        ("ext4", False),
        ("tmpfs", False),
    ],
)
def test_is_case_insensitive_fs_type(fs_type: str, expected: bool) -> None:
    assert is_case_insensitive_fs_type(fs_type) is expected
