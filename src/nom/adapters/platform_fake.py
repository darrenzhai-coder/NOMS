"""测试替身：不触碰真实系统的 ``Platform`` 实现（C-ARCH-13、C-TEST-10）。

所有探测结果由字段决定，``open_browser`` 只记录调用，绝不真正打开浏览器。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["FakePlatform"]


@dataclass(slots=True)
class FakePlatform:
    """可配置的 ``Platform`` 替身，默认等价于"正常的 Linux 桌面环境"。"""

    root: Path = field(default_factory=lambda: Path("/fake/nom"))
    os_tag_value: str = "linux"
    arch_value: str = "x86_64"
    glibc_value: tuple[int, int, int] | None = (2, 28, 0)
    container: bool = False
    readonly_root_value: bool = False
    locale_utf8: bool = True
    case_sensitive: bool = True
    network_fs_paths: frozenset[Path] = field(default_factory=frozenset)
    desktop_shortcut: bool = True
    browser_available: bool = True
    browser_launch_ok: bool = True
    browser_calls: list[str] = field(default_factory=list)
    directory_overrides: dict[str, Path] = field(default_factory=dict)

    # -- 7 个分支构造器（对应 C-TEST-10 要求覆盖的替身场景）------------------
    @classmethod
    def no_browser(cls) -> FakePlatform:
        """无图形会话：无法打开浏览器。"""
        return cls(browser_available=False, browser_launch_ok=False, desktop_shortcut=False)

    @classmethod
    def case_insensitive_fs(cls) -> FakePlatform:
        """大小写不敏感文件系统。"""
        return cls(case_sensitive=False)

    @classmethod
    def network_fs(cls, path: Path) -> FakePlatform:
        """指定路径位于网络文件系统。"""
        return cls(network_fs_paths=frozenset({path}))

    @classmethod
    def old_glibc(cls, version: tuple[int, int, int] = (2, 17, 0)) -> FakePlatform:
        """glibc 低于构建基线（2.28）。"""
        return cls(glibc_value=version)

    @classmethod
    def readonly_root(cls) -> FakePlatform:
        """根文件系统只读。"""
        return cls(readonly_root_value=True)

    @classmethod
    def non_utf8_locale(cls) -> FakePlatform:
        """locale 非 UTF-8（如 ``LANG=C``）。"""
        return cls(locale_utf8=False)

    @classmethod
    def readonly_dir(cls) -> FakePlatform:
        """数据目录不可写（指向受保护路径）。"""
        readonly = Path("/fake/readonly")
        return cls(root=readonly, directory_overrides={"data_dir": readonly})

    # -- 目录 ---------------------------------------------------------------
    def data_dir(self) -> Path:
        """返回数据目录（可被 ``directory_overrides`` 覆盖）。"""
        return self.directory_overrides.get("data_dir", self.root / "data")

    def config_dir(self) -> Path:
        """返回配置目录。"""
        return self.directory_overrides.get("config_dir", self.root / "config")

    def log_dir(self) -> Path:
        """返回日志目录。"""
        return self.directory_overrides.get("log_dir", self.root / "logs")

    def temp_dir(self) -> Path:
        """返回临时目录。"""
        return self.directory_overrides.get("temp_dir", self.root / "tmp")

    # -- 桌面能力 -----------------------------------------------------------
    def can_open_browser(self) -> bool:
        """返回配置的图形会话可用性。"""
        return self.browser_available

    def open_browser(self, url: str) -> bool:
        """记录调用并返回配置结果，绝不打开真实浏览器。"""
        self.browser_calls.append(url)
        return self.browser_available and self.browser_launch_ok

    def supports_desktop_shortcut(self) -> bool:
        """返回配置的快捷方式支持能力。"""
        return self.desktop_shortcut

    # -- 文件系统 -----------------------------------------------------------
    def is_case_sensitive_fs(self, path: Path | None = None) -> bool:
        """返回配置的大小写敏感性。"""
        del path
        return self.case_sensitive

    def is_network_fs(self, path: Path) -> bool:
        """路径在 ``network_fs_paths`` 中时返回 True。"""
        return path in self.network_fs_paths

    # -- 平台信息 -----------------------------------------------------------
    def os_tag(self) -> str:
        """返回配置的平台标签。"""
        return self.os_tag_value

    def arch(self) -> str:
        """返回配置的架构。"""
        return self.arch_value

    def glibc_version(self) -> tuple[int, int, int] | None:
        """返回配置的 glibc 版本。"""
        return self.glibc_value

    def is_container(self) -> bool:
        """返回是否模拟容器环境。"""
        return self.container

    def is_readonly_root(self) -> bool:
        """返回根文件系统是否只读。"""
        return self.readonly_root_value

    def locale_is_utf8(self) -> bool:
        """返回 locale 是否 UTF-8。"""
        return self.locale_utf8
