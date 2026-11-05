"""Linux 平台适配器（C-ARCH-13）。

只允许被 ``nom.bootstrap`` 装配。挂载信息经可注入的 ``mounts_reader`` 读取，
便于在测试中覆盖网络文件系统、只读根等分支，且不触碰真实系统。
"""

from __future__ import annotations

import ctypes
import locale
import os
import platform as platform_module
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from nom.adapters.platform_common import (
    MountEntry,
    is_case_insensitive_fs_type,
    is_network_fs_type,
    normalize_arch,
    parse_mounts,
)

__all__ = ["LinuxPlatform"]

_MOUNTS_PATH = Path("/proc/mounts")
_CGROUP_PATH = Path("/proc/1/cgroup")
_CONTAINER_MARKERS = ("docker", "kubepods", "containerd", "lxc", "podman")


def _read_mounts_file() -> str:
    """读取 ``/proc/mounts``；失败返回空串。"""
    try:
        return _MOUNTS_PATH.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


class LinuxPlatform:
    """``nom.ports.platform.Platform`` 的 Linux 实现。"""

    def __init__(self, mounts_reader: Callable[[], str] | None = None) -> None:
        """``mounts_reader`` 默认读取 ``/proc/mounts``，测试可注入固定文本。"""
        self._read_mounts = mounts_reader or _read_mounts_file

    # -- 目录 ---------------------------------------------------------------
    def _xdg_dir(self, env_name: str, default_relative: str) -> Path:
        """按 XDG 规则取目录，缺失时回退 ``~/<default_relative>``。"""
        value = os.environ.get(env_name)
        if value:
            return Path(value) / "nom"
        return Path.home() / default_relative / "nom"

    def data_dir(self) -> Path:
        """返回 ``$XDG_DATA_HOME/nom`` 或 ``~/.local/share/nom``。"""
        return self._xdg_dir("XDG_DATA_HOME", ".local/share")

    def config_dir(self) -> Path:
        """返回 ``$XDG_CONFIG_HOME/nom`` 或 ``~/.config/nom``。"""
        return self._xdg_dir("XDG_CONFIG_HOME", ".config")

    def log_dir(self) -> Path:
        """返回 ``$XDG_STATE_HOME/nom/logs`` 或 ``~/.local/state/nom/logs``。"""
        return self._xdg_dir("XDG_STATE_HOME", ".local/state") / "logs"

    def temp_dir(self) -> Path:
        """返回系统临时目录下的 ``nom``。"""
        return Path(tempfile.gettempdir()) / "nom"

    # -- 桌面能力 -----------------------------------------------------------
    def can_open_browser(self) -> bool:
        """存在图形会话且非容器时返回 True。"""
        has_display = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
        return has_display and not self.is_container()

    def open_browser(self, url: str) -> bool:
        """调用 ``xdg-open``；命令不存在时返回 False。"""
        try:
            subprocess.Popen(
                ["xdg-open", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
        except (FileNotFoundError, PermissionError, OSError):
            return False
        return True

    def supports_desktop_shortcut(self) -> bool:
        """有图形会话且存在桌面目录时返回 True。"""
        if not self.can_open_browser():
            return False
        desktop_env = os.environ.get("XDG_DESKTOP_DIR")
        candidates = [Path(desktop_env)] if desktop_env else []
        candidates.append(Path.home() / "Desktop")
        return any(path.is_dir() for path in candidates)

    # -- 文件系统 -----------------------------------------------------------
    def _mounts(self) -> list[MountEntry]:
        """解析挂载表；失败返回空列表，由调用方回退。"""
        return parse_mounts(self._read_mounts())

    @staticmethod
    def _as_posix_string(target: Path) -> str:
        """把路径转成 POSIX 字符串，保证在任意宿主平台上判断一致。"""
        raw = str(target).replace("\\", "/")
        if not raw.startswith("/"):
            raw = "/" + raw
        return raw.rstrip("/") or "/"

    def _mount_for(self, target: Path) -> MountEntry | None:
        """按最长前缀匹配返回 ``target`` 所在挂载项（纯字符串匹配）。"""
        target_str = self._as_posix_string(target)
        best: MountEntry | None = None
        best_length = -1
        for entry in self._mounts():
            mount_point = entry.mount_point.rstrip("/") or "/"
            matched = (
                mount_point == "/"
                or target_str == mount_point
                or target_str.startswith(mount_point + "/")
            )
            if matched and len(mount_point) > best_length:
                best = entry
                best_length = len(mount_point)
        return best

    def is_case_sensitive_fs(self, path: Path | None = None) -> bool:
        """依据根文件系统类型判断；无法判定时按 Linux 常见情况返回 True。"""
        entry = self._mount_for(path or Path("/"))
        if entry is None:
            return True
        return not is_case_insensitive_fs_type(entry.fs_type)

    def is_network_fs(self, path: Path) -> bool:
        """依据最长前缀挂载项判断是否网络文件系统。"""
        entry = self._mount_for(path)
        if entry is None:
            return False
        return is_network_fs_type(entry.fs_type)

    def is_readonly_root(self) -> bool:
        """根挂载项 options 含 ``ro`` 时返回 True。"""
        entry = self._mount_for(Path("/"))
        if entry is None or entry.mount_point.rstrip("/") != "":
            return False
        return "ro" in entry.options.split(",")

    # -- 平台信息 -----------------------------------------------------------
    def os_tag(self) -> str:
        """返回 ``linux``。"""
        return "linux"

    def arch(self) -> str:
        """返回归一化 CPU 架构。"""
        return normalize_arch(platform_module.machine())

    def glibc_version(self) -> tuple[int, int, int] | None:
        """返回运行时 glibc 版本；解析失败返回 None。"""
        raw: str | None = None
        try:
            libc = ctypes.CDLL("libc.so.6")
            libc.gnu_get_libc_version.restype = ctypes.c_char_p
            value = libc.gnu_get_libc_version()
            if value:
                raw = value.decode("ascii")
        except (OSError, AttributeError, UnicodeDecodeError):
            raw = None
        if raw is None:
            confstr = getattr(os, "confstr", None)
            if confstr is not None:
                try:
                    raw = confstr("CS_GNU_LIBC_VERSION")
                except (ValueError, OSError):
                    raw = None
        if not raw:
            return None
        parts = raw.split()
        numbers = parts[-1].split(".")
        try:
            major = int(numbers[0])
            minor = int(numbers[1]) if len(numbers) > 1 else 0
            patch = int(numbers[2]) if len(numbers) > 2 else 0
        except (IndexError, ValueError):
            return None
        return (major, minor, patch)

    def is_container(self) -> bool:
        """依据容器标记文件与 init cgroup 判断。"""
        if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
            return True
        try:
            cgroup = _CGROUP_PATH.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        return any(marker in cgroup for marker in _CONTAINER_MARKERS)

    def locale_is_utf8(self) -> bool:
        """检查 locale 环境变量是否声明 UTF-8。"""
        for name in ("LC_ALL", "LC_CTYPE", "LANG"):
            value = os.environ.get(name)
            if value:
                normalized = value.lower().replace("-", "")
                return "utf8" in normalized
        try:
            return locale.getpreferredencoding(False).lower().replace("-", "") == "utf8"
        except (LookupError, ValueError):
            return False
