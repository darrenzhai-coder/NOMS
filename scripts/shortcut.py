"""Windows 快捷方式生成辅助模块（C-PKG-07）。

与 package.py 拆分以控制单文件行数（C-ARCH-08）。
"""

from __future__ import annotations

import platform
import sys
from pathlib import Path


def create_windows_shortcut(output_dir: Path, exe_name: str) -> bool:
    """为 Windows onedir 产物创建开始菜单/桌面快捷方式（C-PKG-07）。

    在非 Windows 环境跳过（返回 True 表示「无需处理」）。
    pywin32 缺失时降级返回 False，不影响产物。
    """
    if platform.system().lower() != "windows":
        return True

    try:
        import win32com.client  # type: ignore[import-untyped]
    except ImportError:
        print("  警告：pywin32 未安装，跳过快捷方式生成", file=sys.stderr)
        return False

    exe_path = output_dir / exe_name
    if not exe_path.exists():
        print(f"  错误：可执行文件不存在 {exe_path}", file=sys.stderr)
        return False

    shell = win32com.client.Dispatch("WScript.Shell")
    desktop_folder = Path(shell.SpecialFolders("Desktop"))
    shortcut_path = desktop_folder / "核电智能运维平台.lnk"

    try:
        shortcut = shell.CreateShortcut(str(shortcut_path))
        shortcut.TargetPath = str(exe_path)
        shortcut.WorkingDirectory = str(output_dir)
        shortcut.Description = "核电设备智能运维平台（NOM）"
        shortcut.IconLocation = str(exe_path / ",0")
        shortcut.save()
        print(f"  快捷方式: {shortcut_path}")
        return True
    except OSError as exc:
        print(f"  快捷方式生成失败: {exc}", file=sys.stderr)
        return False
