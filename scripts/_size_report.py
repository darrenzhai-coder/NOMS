#!/usr/bin/env python
"""体积校验报告生成（C-PKG-03/C-PKG-04）。

独立模块以避免 package.py 超过 400 行限制。
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

__all__ = [
    "_generate_size_report",
    "_get_largest_files",
]


def _get_largest_files(root: Path, top: int = 20) -> list[tuple[str, int]]:
    """获取目录内最大的文件列表。"""
    files: list[tuple[str, int]] = []
    for path in root.rglob("*"):
        if path.is_file():
            try:
                rel_path = str(path.relative_to(root))
                files.append((rel_path, path.stat().st_size))
            except OSError:
                continue
    files.sort(key=lambda x: x[1], reverse=True)
    return files[:top]


def _generate_size_report(
    output_dir: Path,
    total_mb: float,
    largest_files: list[tuple[str, int]],
    version: str,
    platform_tag: str,
    max_size_mb: int,
) -> str:
    """生成体积校验报告（C-PKG-03/C-PKG-04）。"""
    lines = [
        "# NOM 体积校验报告",
        f"# Generated: {datetime.now(UTC).isoformat()}",
        "",
        f"artifact: nom-{version}-{platform_tag}",
        f"total_size_mb: {total_mb:.2f}",
        f"max_size_mb: {max_size_mb}",
        f"status: {'PASS' if total_mb <= max_size_mb else 'FAIL'}",
        "",
        "## Largest Files (top 20)",
        "",
        "| 文件路径 | 大小 (MB) | 占比 |",
        "|---|---|---|",
    ]

    total_bytes = total_mb * 1024 * 1024
    for path, size in largest_files:
        size_mb = size / 1024 / 1024
        ratio = (size / total_bytes * 100) if total_bytes > 0 else 0
        lines.append(f"| {path} | {size_mb:.2f} | {ratio:.1f}% |")

    lines.extend(
        [
            "",
            "## 体积分解",
            "",
            "| 组件 | 大小 (MB) | 说明 |",
            "|---|---|---|",
        ]
    )

    # 按类型分组统计
    categories: dict[str, int] = {}
    for path, size in largest_files:
        if path.startswith("_internal/"):
            if path.endswith(".dll"):
                cat = "_internal/dll"
            elif path.endswith(".pyd"):
                cat = "_internal/pyd"
            elif "pyarrow" in path:
                cat = "_internal/pyarrow"
            elif "duckdb" in path:
                cat = "_internal/duckdb"
            elif "scipy" in path:
                cat = "_internal/scipy"
            elif "numpy" in path:
                cat = "_internal/numpy"
            else:
                cat = "_internal/other"
        elif path == "nom.exe":
            cat = "executable"
        else:
            cat = "data"
        categories[cat] = categories.get(cat, 0) + size

    for cat, size in sorted(categories.items(), key=lambda x: x[1], reverse=True):
        size_mb = size / 1024 / 1024
        ratio = (size / total_bytes * 100) if total_bytes > 0 else 0
        desc = {
            "executable": "主程序入口",
            "_internal/pyarrow": "Parquet/Arrow 数据处理",
            "_internal/duckdb": "嵌入式数据库",
            "_internal/scipy": "科学计算（sklearn 依赖）",
            "_internal/numpy": "数值计算基础",
            "_internal/dll": "Windows 动态库",
            "_internal/pyd": "Python 扩展模块",
            "_internal/other": "其他内部文件",
            "data": "静态资源/模板/配置",
        }.get(cat, "")
        lines.append(f"| {cat} | {size_mb:.2f} | {desc} |")

    lines.extend(
        [
            "",
            "## 裁剪措施",
            "",
            "- excludes 裁剪：测试/开发工具/未使用重型依赖（scipy.stats/matplotlib/pandas 等）",
            "- UPX 压缩：已启用（部分 DLL 排除以避免兼容性问题）",
            "",
            "## 若超标建议",
            "",
            "1. 检查 UPX 是否安装：`upx --version`",
            "2. 评估 scipy 子模块裁剪（当前已排除 stats/io/signal 等）",
            "3. 考虑 pyarrow 按需加载（当前为全量打包）",
            "",
        ]
    )

    return "\n".join(lines)
