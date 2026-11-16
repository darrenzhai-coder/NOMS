#!/usr/bin/env python
"""PyInstaller spec 生成（C-PKG-01: onedir）。

独立模块以控制 package.py 行数 ≤400。
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["DATA_PATTERNS", "generate_spec"]

# 随包资源清单（config/**/*.yaml 覆盖规则/FMEA/分类/数据源/映射；只收 *.yaml，
# 用户本地 config/local.yaml 不入包，C-DATA-15）
DATA_PATTERNS = [
    "templates/**/*.html",
    "static/**/*",
    "config/**/*.yaml",
    "alembic.ini",
    "alembic/**/*",
    "docs/adr/*.md",
    "docs/exceptions.md",
    "CHANGELOG.md",
    "README.md",
    # /api/links/* 静态一致性校验所需源码文件（R-M4-PKG-02，2026-11-16 拍板随包）
    "src/nom/pages/**/*.py",
    "src/nom/api/routes/pages.py",
]

# PyInstaller 隐藏导入（sklearn / duckdb / pyarrow 等需要显式声明）
HIDDEN_IMPORTS = [
    "sklearn.neighbors._partition_nodes",
    "sklearn.neighbors._ball_tree",
    "sklearn.neighbors._kd_tree",
    "sklearn.neighbors._dist_metrics",
    "sklearn.utils._cython_blas",
    "sklearn.utils._typedefs",
    "sklearn.utils._heap",
    "sklearn.utils._sorting",
    "sklearn.utils._vector_sentinel",
    "pyarrow",
    "duckdb",
]

# PyInstaller excludes 裁剪（C-PKG-03：体积 ≤150MB）
# 排除不必要模块：测试、文档、开发工具、未使用的重型可选依赖
EXCLUDES = [
    # 测试相关
    "pytest",
    "pytest_cov",
    "_pytest",
    "unittest",
    "unittest.*",
    "doctest",
    "test",
    "test.*",
    "tests",
    "tests.*",
    # 文档/开发工具
    "sphinx",
    "sphinx.*",
    "ruff",
    "ruff.*",
    "mypy",
    "mypy.*",
    "import_linter",
    "import_linter.*",
    "pip_audit",
    "pip_audit.*",
    "pip_tools",
    "pip_tools.*",
    "build",
    "build.*",
    "coverage",
    "coverage.*",
    "cyclonedx_python_lib",
    "cyclonedx_python_lib.*",
    "defusedxml",
    "defusedxml.*",
    "grimp",
    "grimp.*",
    "boolean_py",
    "boolean_py.*",
    "license_expression",
    "license_expression.*",
    # 重型但本平台未使用的可选依赖
    "matplotlib",
    "matplotlib.*",
    "plotly",
    "plotly.*",
    "seaborn",
    "seaborn.*",
    "pandas",
    "pandas.*",
    "cloudpickle",
    "cloudpickle.*",
    # scipy 子模块（仅保留 sklearn 需要的部分）
    "scipy.stats",
    "scipy.stats.*",
    "scipy.io",
    "scipy.io.*",
    "scipy.signal",
    "scipy.signal.*",
    "scipy.ndimage",
    "scipy.ndimage.*",
    "scipy.interpolate",
    "scipy.interpolate.*",
    "scipy.spatial",
    "scipy.spatial.*",
    "scipy.special",
    "scipy.special.*",
    # 网络客户端（本平台离线单机，服务端依赖保留）
    "requests",
    "requests.*",
    "urllib3",
    "urllib3.*",
    "httpx",
    "httpx.*",
    "httpcore",
    "httpcore.*",
    "certifi",
    "certifi.*",
    "charset_normalizer",
    "charset_normalizer.*",
    "filelock",
    "filelock.*",
    "cachecontrol",
    "cachecontrol.*",
    # 注意：annotated_doc / annotated_types / anyio / click / colorama 是
    # FastAPI、Starlette、pydantic v2 与 uvicorn 的**运行时必需**依赖，禁止加入
    # excludes——2026-11-16 实测裁剪后产物启动依次报
    # ModuleNotFoundError: 'annotated_doc' / 'click'。
    "argon2_cffi_bindings",
    "argon2_cffi_bindings.*",
    "cffi",
    "cffi.*",
    "pycparser",
    "pycparser.*",
]

# UPX 配置（C-PKG-04：体积优化）
# Windows 上部分 DLL 不兼容 UPX，需排除
UPX_EXCLUDE = [
    "python311.dll",  # 系统 DLL 不压缩
    "libcrypto-1_1.dll",  # OpenSSL 不压缩
    "libssl-1_1.dll",  # OpenSSL 不压缩
    "arrow.dll",  # pyarrow 主库压缩后启动变慢
    "_internal/",  # 排除整个 _internal 目录（实测压缩收益低）
]


def generate_spec(
    platform_tag: str,
    data_files: list[tuple[str, str]],
    repo_root: Path | None = None,
) -> str:
    """生成 PyInstaller spec 文件。

    Args:
        platform_tag: 平台标签（windows-x86_64 或 x86_64-linux-gnu）
        data_files: 数据文件列表 (source_path, dest_dir)
        repo_root: 仓库根目录；缺省取本文件所在 ``scripts/`` 的上级目录

    Returns:
        spec 文件内容
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[1]
    entry = repo_root / "src" / "nom" / "__main__.py"
    datas_lines = [f"        (r'{src}', r'{dest}')," for src, dest in data_files]
    hidden_lines = [f"        '{imp}'," for imp in HIDDEN_IMPORTS]
    exclude_lines = [f"        '{exc}'," for exc in EXCLUDES]
    upx_exclude_lines = [f"        '{exc}'," for exc in UPX_EXCLUDE]

    return f"""# -*- mode: python -*-
# PyInstaller spec for NOM (C-PKG-01: onedir)
# excludes 裁剪：移除测试/开发工具/未使用重型依赖（C-PKG-03）

block_cipher = None

a = Analysis(
    [r'{entry}'],
    pathex=[r'{repo_root}'],
    binaries=[],
    datas=[
{chr(10).join(datas_lines)}
    ],
    hiddenimports=[
{chr(10).join(hidden_lines)}
    ],
    hookspath=[],
    hooksconfig={{}},  # type: ignore[no-untyped-call]
    runtime_hooks=[],
    excludes=[
{chr(10).join(exclude_lines)}
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='nom',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[
{chr(10).join(upx_exclude_lines)}
    ],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[
{chr(10).join(upx_exclude_lines)}
    ],
    name='nom',
)
"""
