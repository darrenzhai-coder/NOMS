"""平台能力端口（C-ARCH-13）。

业务代码只依赖本协议，不感知具体操作系统；平台差异全部由
``nom.adapters.platform_windows`` / ``nom.adapters.platform_linux`` 实现，
测试用 ``nom.adapters.platform_fake.FakePlatform`` 替身。

本模块只定义契约，不得 import ``os`` / ``platform`` / ``subprocess``，
也不得包含任何平台分支实现。
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

__all__ = ["Platform"]


@runtime_checkable
class Platform(Protocol):
    """平台能力集合，共 15 个方法（顺序与 C-ARCH-13 一致）。"""

    def data_dir(self) -> Path:
        """返回默认数据目录。

        Windows 为 ``%APPDATA%/NOM``（C-DATA-15）；Linux 为
        ``$XDG_DATA_HOME/nom`` 或 ``~/.local/share/nom``。
        显式 ``--data-dir`` 的覆盖发生在上层配置合并，不在本方法内。
        """

    def config_dir(self) -> Path:
        """返回默认配置目录（含 ``local.yaml``）。"""

    def log_dir(self) -> Path:
        """返回默认日志目录。"""

    def temp_dir(self) -> Path:
        """返回本程序专用的临时目录。"""

    def can_open_browser(self) -> bool:
        """返回当前是否存在可用的图形会话，可用于打开浏览器。"""

    def open_browser(self, url: str) -> bool:
        """请求平台打开浏览器访问 ``url``。

        返回是否成功发起打开动作；不等待浏览器进程结束，也不校验页面是否加载。
        """

    def is_case_sensitive_fs(self, path: Path | None = None) -> bool:
        """返回 ``path`` 所在文件系统是否区分大小写。

        ``path`` 为 ``None`` 时取根文件系统。实现必须只读（C-ARCH-16），
        禁止通过创建临时文件探测。
        """

    def is_network_fs(self, path: Path) -> bool:
        """返回 ``path`` 是否位于网络文件系统上（C-DATA-16 禁止 WAL 于此）。"""

    def supports_desktop_shortcut(self) -> bool:
        """返回当前环境是否支持创建桌面快捷方式。"""

    def os_tag(self) -> str:
        """返回归一化平台标签：``windows`` 或 ``linux``。"""

    def arch(self) -> str:
        """返回归一化 CPU 架构：``x86_64`` 或 ``aarch64``。"""

    def glibc_version(self) -> tuple[int, int, int] | None:
        """返回运行时 glibc 版本（主, 次, 修订）。

        Windows 返回 ``None``。构建基座的实际值由 ``BUILD-INFO.txt`` 记录，
        不通过本方法推断（C-ARCH-13）。
        """

    def is_container(self) -> bool:
        """返回当前是否运行在容器内。"""

    def is_readonly_root(self) -> bool:
        """返回根文件系统是否以只读方式挂载。"""

    def locale_is_utf8(self) -> bool:
        """返回当前 locale 是否可安全处理 UTF-8（无 ``LANG=C`` 假设）。"""
