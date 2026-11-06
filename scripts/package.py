#!/usr/bin/env python
"""打包脚本：PyInstaller onedir（Windows + Linux 各构建一次）。

用法::

    python scripts/package.py --platform windows  # 在 Windows 上构建
    python scripts/package.py --platform linux     # 在 glibc ≤2.28 的容器内构建

产物::

    dist/nom-{version}-{platform}/
    dist/nom-{version}-{platform}.tar.gz

约束::

    - C-PKG-01：PyInstaller onedir（非 onefile）
    - C-PKG-02：glibc 下限 ≥2.28，用 manylinux_2_28 / rockylinux:8 构建
    - C-PKG-03：BUILD-INFO.txt 随产物分发
    - C-PKG-04：产物体积 ≤150MB（Windows/Linux onedir）
    - C-DEP-09：记录构建镜像 digest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

__all__ = ["main"]

REPO_ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = REPO_ROOT / "dist"
BUILD_DIR = REPO_ROOT / "build"

# 需要随打包收集的静态资源与模板
DATA_PATTERNS = [
    "templates/**/*.html",
    "static/**/*",
    "config/default.yaml",
    "alembic.ini",
    "alembic/**/*",
    "docs/adr/*.md",
    "docs/exceptions.md",
    "CHANGELOG.md",
    "README.md",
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


def get_version() -> str:
    """从包元数据读取版本号（单一来源）。"""
    try:
        from importlib.metadata import version as _v
        return _v("nom")
    except Exception:  # noqa: BLE001
        return "0.1.0"


def get_platform_tag() -> str:
    """返回平台标签。"""
    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "windows":
        return "windows-x86_64"
    if system == "linux":
        return f"linux-{machine}"
    return f"{system}-{machine}"


def collect_data_files() -> list[tuple[str, str]]:
    """收集需要打包的数据文件，返回 (source_path, dest_dir) 列表。"""
    files: list[tuple[str, str]] = []
    for pattern in DATA_PATTERNS:
        for path in REPO_ROOT.glob(pattern):
            if path.is_file():
                # 计算相对于 REPO_ROOT 的目录
                rel_dir = str(path.parent.relative_to(REPO_ROOT))
                files.append((str(path), rel_dir))
    return files


def generate_build_info(platform_tag: str) -> str:
    """生成 BUILD-INFO.txt 内容（C-PKG-10）。"""
    now = datetime.now(timezone.utc)
    info = {
        "version": get_version(),
        "platform": platform_tag,
        "build_time": now.isoformat(),
        "python_version": platform.python_version(),
        "glibc_minimum": "2.28",
        "commit_sha": os.environ.get("GITHUB_SHA", "unknown"),
        "builder_image": os.environ.get("BUILDER_IMAGE", "unknown"),
        "builder_digest": os.environ.get("BUILDER_DIGEST", "unknown"),
    }
    lines = [f"# NOM BUILD INFO (C-PKG-10)", ""]
    for key, value in info.items():
        lines.append(f"{key}={value}")
    lines.append("")
    lines.append("# Runtime dependencies (from requirements.lock)")
    lines.append("# See requirements.lock for full hash-locked list")
    return "\n".join(lines)


def compute_sha256(path: Path) -> str:
    """计算文件 sha256。"""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_windows() -> int:
    """Windows onedir 构建。"""
    version = get_version()
    platform_tag = "windows-x86_64"
    output_dir = DIST_DIR / f"nom-{version}-{platform_tag}"
    spec_path = BUILD_DIR / "nom.spec"

    print(f"=== Building NOM {version} for Windows ===")

    # 清理旧产物
    if output_dir.exists():
        shutil.rmtree(output_dir)
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    # 收集数据文件
    data_files = collect_data_files()
    print(f"  Collected {len(data_files)} data files")

    # 生成 PyInstaller spec
    spec_content = generate_spec(platform_tag, data_files)
    spec_path.write_text(spec_content, encoding="utf-8")
    print(f"  Generated spec: {spec_path}")

    # 运行 PyInstaller
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--clean",
        "--noconfirm",
        "--workpath", str(BUILD_DIR / "build"),
        "--distpath", str(DIST_DIR),
        "--specpath", str(BUILD_DIR),
        str(spec_path),
    ]
    print(f"  Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  PyInstaller failed:\n{result.stderr}")
        return result.returncode

    # 重命名输出目录
    default_output = DIST_DIR / "nom"
    if default_output.exists() and not output_dir.exists():
        default_output.rename(output_dir)

    # 写入 BUILD-INFO.txt
    build_info = generate_build_info(platform_tag)
    (output_dir / "BUILD-INFO.txt").write_text(build_info, encoding="utf-8")

    # 计算产物 sha256
    sha256 = compute_sha256(output_dir / "nom.exe") if (output_dir / "nom.exe").exists() else "N/A"
    (output_dir / "BUILD-INFO.sha256").write_text(f"{sha256}  nom.exe\n", encoding="utf-8")

    # 打包为 tar.gz（便于分发）
    tar_path = DIST_DIR / f"nom-{version}-{platform_tag}.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(output_dir, arcname=f"nom-{version}-{platform_tag}")

    print(f"  Output: {output_dir}")
    print(f"  Archive: {tar_path}")
    print(f"  Size: {output_dir.stat().st_size / 1024 / 1024:.1f} MB")
    print(f"  SHA256: {sha256}")

    return 0


def generate_spec(platform_tag: str, data_files: list[tuple[str, str]]) -> str:
    """生成 PyInstaller spec 文件。"""
    version = get_version()

    # 数据文件映射
    datas_lines = []
    for src, dest in data_files:
        datas_lines.append(f"    (r'{src}', r'{dest}'),")

    # 隐藏导入
    hiddenimports_lines = []
    for imp in HIDDEN_IMPORTS:
        hiddenimports_lines.append(f"        '{imp}',")

    return f"""# -*- mode: python -*-
# PyInstaller spec for NOM (C-PKG-01: onedir)

block_cipher = None

a = Analysis(
    ['src/nom/__main__.py'],
    pathex=[r'{str(REPO_ROOT)}'],
    binaries=[],
    datas=[
{chr(10).join(datas_lines)}
    ],
    hiddenimports=[
{chr(10).join(hiddenimports_lines)}
    ],
    hookspath=[],
    hooksconfig={{}},  # type: ignore[no-untyped-call]
    runtime_hooks=[],
    excludes=[],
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
    upx_exclude=[],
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
    upx_exclude=[],
    name='nom',
)
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NOM 打包脚本")
    parser.add_argument(
        "--platform",
        choices=["windows", "linux"],
        required=True,
        help="目标平台",
    )
    args = parser.parse_args(argv)

    if args.platform == "windows":
        return build_windows()
    else:
        print("Linux 构建请在 glibc ≤2.28 容器内执行，见 deploy/linux/build.sh")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())