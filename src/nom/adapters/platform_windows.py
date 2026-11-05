"""Windows 平台适配器（C-ARCH-13）。

只允许被 ``nom.bootstrap`` 装配。所有探测均为只读，不创建临时文件。
"""

from __future__ import annotations

import ctypes
import os
import platform as platform_module
import sys
import tempfile
from pathlib import Path

from nom.adapters.platform_common import normalize_arch

__all__ = ["WindowsPlatform"]

_DRIVE_REMOTE = 4


class WindowsPlatform:
    """``nom.ports.platform.Platform`` 的 Windows 实现。"""

    def data_dir(self) -> Path:
        """返回 ``%LOCALAPPDATA%/NOM``；缺失时回退用户目录。"""
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            return Path(local_appdata) / "NOM"
        return Path.home() / "AppData" / "Local" / "NOM"

    def config_dir(self) -> Path:
        """返回数据目录下的 ``config``。"""
        return self.data_dir() / "config"

    def log_dir(self) -> Path:
        """返回数据目录下的 ``logs``。"""
        return self.data_dir() / "logs"

    def temp_dir(self) -> Path:
        """返回系统临时目录下的 ``nom``。"""
        return Path(tempfile.gettempdir()) / "nom"

    def can_open_browser(self) -> bool:
        """存在交互式桌面会话且非远程 SSH 时返回 True。"""
        session = os.environ.get("SESSIONNAME", "")
        if not session:
            return False
        return not os.environ.get("SSH_CONNECTION")

    def open_browser(self, url: str) -> bool:
        """调用系统默认浏览器；发起失败返回 False。"""
        startfile = getattr(os, "startfile", None)
        if startfile is None:
            return False
        try:
            startfile(url)
        except OSError:
            return False
        return True

    def is_case_sensitive_fs(self, path: Path | None = None) -> bool:
        """NTFS 默认不区分大小写；不做写探测。"""
        del path
        return False

    def is_network_fs(self, path: Path) -> bool:
        """用 ``GetDriveTypeW`` 判断是否为网络驱动器。"""
        drive = path.drive
        if not drive:
            return False
        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return False
        get_drive_type = getattr(windll.kernel32, "GetDriveTypeW", None)
        if get_drive_type is None:
            return False
        try:
            return int(get_drive_type(f"{drive}\\")) == _DRIVE_REMOTE
        except (OSError, ValueError):
            return False

    def supports_desktop_shortcut(self) -> bool:
        """Windows 桌面支持创建快捷方式。"""
        return True

    def os_tag(self) -> str:
        """返回 ``windows``。"""
        return "windows"

    def arch(self) -> str:
        """返回归一化 CPU 架构。"""
        return normalize_arch(platform_module.machine())

    def glibc_version(self) -> tuple[int, int, int] | None:
        """Windows 无 glibc，返回 None（C-ARCH-13）。"""
        return None

    def is_container(self) -> bool:
        """Windows 容器环境判断（通常为 False）。"""
        if os.environ.get("CONTAINER") or os.environ.get("DOCKER"):
            return True
        return Path("/.dockerenv").exists()

    def is_readonly_root(self) -> bool:
        """Windows 不暴露只读根文件系统概念，恒为 False。"""
        return False

    def locale_is_utf8(self) -> bool:
        """判断文件系统编码是否为 UTF-8。"""
        try:
            return sys.getfilesystemencoding().lower().replace("-", "") == "utf8"
        except (LookupError, ValueError):
            return True
