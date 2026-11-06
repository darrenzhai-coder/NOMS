#!/usr/bin/env python
"""打包脚本：PyInstaller onedir（Windows + Linux 各构建一次）。

用法::

    python scripts/package.py --platform windows  # 在 Windows 上构建
    python scripts/package.py --platform linux     # 在 glibc ≤2.28 的 Linux 容器内构建

产物::

    dist/nom-{version}-{platform}/
    dist/nom-{version}-{platform}.tar.gz

约束::

    - C-PKG-01：PyInstaller onedir（非 onefile）
    - C-PKG-02：构建基线 glibc ≤2.28（manylinux_2_28 / rockylinux:8）
    - C-PKG-03：BUILD-INFO.txt 随产物分发
    - C-PKG-04：产物体积 ≤150MB（Windows/Linux onedir）
    - C-DEP-09：记录构建镜像 digest
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

__all__ = [
    "ensure_glibc_floor",
    "get_platform_tag",
    "main",
    "parse_glibc_version",
]

REPO_ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = REPO_ROOT / "dist"
BUILD_DIR = REPO_ROOT / "build"

GLIBC_FLOOR = (2, 28)
GLIBC_PATTERN = re.compile(r"(\d+)\.(\d+)")

WINDOWS_TAG = "windows-x86_64"
MAX_ARTIFACT_MB = 150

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

MACHINE_ALIASES = {
    "amd64": "x86_64",
    "x86_64": "x86_64",
    "arm64": "aarch64",
    "aarch64": "aarch64",
}


def get_version() -> str:
    """从包元数据读取版本号（单一来源）。"""
    try:
        from importlib.metadata import version as _v

        return _v("nom")
    except Exception:  # noqa: BLE001
        return "0.1.0"


def get_commit_sha() -> str:
    """获取真实 commit SHA（A-02：禁止 ``unknown`` 占位）。"""
    for name in ("GITHUB_SHA", "NOM_COMMIT_SHA"):
        value = os.environ.get(name)
        if value:
            return value
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise RuntimeError("无法执行 git，且未设置 GITHUB_SHA/NOM_COMMIT_SHA") from exc
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(
            "无法确定 commit_sha：请在 git 仓库内构建或设置 GITHUB_SHA/NOM_COMMIT_SHA"
        )
    return result.stdout.strip()


def get_builder_info(platform_tag: str) -> tuple[str, str]:
    """获取构建镜像信息（C-DEP-09）。

    Windows 原生构建明确标记为 ``native``；Linux 构建必须提供真实镜像与 digest，
    否则拒绝生成 BUILD-INFO，避免把 ``unknown`` 写进交付物。
    """
    image = os.environ.get("BUILDER_IMAGE", "")
    digest = os.environ.get("BUILDER_DIGEST", "")
    if platform_tag == WINDOWS_TAG:
        return image or "native-windows", digest or "native"
    if not image or not digest:
        raise RuntimeError("Linux 构建必须设置 BUILDER_IMAGE 与 BUILDER_DIGEST（C-DEP-09）")
    return image, digest


def normalize_machine(machine: str) -> str:
    """把平台机器名归一化为产物标签使用的形式。"""
    key = machine.lower()
    return MACHINE_ALIASES.get(key, key)


def get_platform_tag() -> str:
    """返回平台标签。

    命名必须与 ``docs/DEPLOYMENT.md`` 和 ``scripts/smoke_test.py`` 保持一致：
    Windows ``windows-x86_64``，Linux ``x86_64-linux-gnu``。
    """
    system = platform.system().lower()
    machine = normalize_machine(platform.machine())
    if system == "windows":
        return WINDOWS_TAG
    if system == "linux":
        return f"{machine}-linux-gnu"
    return f"{system}-{machine}"


def parse_glibc_version(output: str) -> tuple[int, int] | None:
    """从 ``ldd --version`` 输出解析 glibc 主次版本。"""
    match = GLIBC_PATTERN.search(output)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2))


def read_glibc_version() -> tuple[int, int] | None:
    """读取当前构建环境的 glibc 版本；失败返回 ``None``。"""
    try:
        result = subprocess.run(
            ["ldd", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return parse_glibc_version(result.stdout or result.stderr)


def _format_version(version: tuple[int, int]) -> str:
    return ".".join(str(part) for part in version)


def ensure_glibc_floor() -> None:
    """校验构建环境 glibc 不高于基线（C-PKG-02）。

    在更高版本 glibc 上构建的产物会隐式依赖新符号，无法在目标系统运行，
    因此这里必须拒绝构建，而不是仅打印警告。
    """
    version = read_glibc_version()
    if version is None:
        raise RuntimeError("无法读取 glibc 版本，拒绝构建（C-PKG-02）")
    if version > GLIBC_FLOOR:
        raise RuntimeError(
            f"构建环境 glibc {_format_version(version)} 高于基线 "
            f"{_format_version(GLIBC_FLOOR)}，产物将无法在目标系统运行"
        )


def collect_data_files() -> list[tuple[str, str]]:
    """收集需要打包的数据文件，返回 (source_path, dest_dir) 列表。"""
    files: list[tuple[str, str]] = []
    for pattern in DATA_PATTERNS:
        for path in REPO_ROOT.glob(pattern):
            if path.is_file():
                rel_dir = str(path.parent.relative_to(REPO_ROOT))
                files.append((str(path), rel_dir))
    return files


def generate_build_info(platform_tag: str, glibc_build: str = "N/A") -> str:
    """生成 BUILD-INFO.txt 内容（C-PKG-10 / A-02）。

    ``commit_sha``、``builder_image``、``builder_digest`` 必须来自真实构建环境，
    不接受 ``unknown`` 占位值。
    """
    now = datetime.now(UTC)
    glibc_minimum = "N/A" if platform_tag == WINDOWS_TAG else _format_version(GLIBC_FLOOR)
    builder_image, builder_digest = get_builder_info(platform_tag)
    info = {
        "version": get_version(),
        "platform": platform_tag,
        "build_time": now.isoformat(),
        "python_version": platform.python_version(),
        "glibc_minimum": glibc_minimum,
        "glibc_build": glibc_build,
        "commit_sha": get_commit_sha(),
        "builder_image": builder_image,
        "builder_digest": builder_digest,
    }
    lines = ["# NOM BUILD INFO (C-PKG-10)", ""]
    for key, value in info.items():
        lines.append(f"{key}={value}")
    lines.append("")
    lines.append("# Runtime dependencies (from requirements.lock)")
    lines.append("# See requirements.lock for full hash-locked list")
    return "\n".join(lines)


def compute_sha256(path: Path) -> str:
    """计算文件 sha256。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_size(root: Path) -> int:
    """递归统计目录体积（字节）。"""
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def generate_spec(platform_tag: str, data_files: list[tuple[str, str]]) -> str:
    """生成 PyInstaller spec 文件。"""
    entry = REPO_ROOT / "src" / "nom" / "__main__.py"
    datas_lines = [f"        (r'{src}', r'{dest}')," for src, dest in data_files]
    hidden_lines = [f"        '{imp}'," for imp in HIDDEN_IMPORTS]
    return f"""# -*- mode: python -*-
# PyInstaller spec for NOM (C-PKG-01: onedir)

block_cipher = None

a = Analysis(
    [r'{entry}'],
    pathex=[r'{REPO_ROOT}'],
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


def build_onedir(platform_tag: str) -> int:
    """按平台标签执行 PyInstaller onedir 构建。"""
    version = get_version()
    exe_name = "nom.exe" if platform_tag == WINDOWS_TAG else "nom"
    output_dir = DIST_DIR / f"nom-{version}-{platform_tag}"
    spec_path = BUILD_DIR / "nom.spec"

    print(f"=== Building NOM {version} for {platform_tag} ===")

    if output_dir.exists():
        shutil.rmtree(output_dir)
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    data_files = collect_data_files()
    print(f"  Collected {len(data_files)} data files")

    spec_content = generate_spec(platform_tag, data_files)
    spec_path.write_text(spec_content, encoding="utf-8")
    print(f"  Generated spec: {spec_path}")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--workpath",
        str(BUILD_DIR / "build"),
        "--distpath",
        str(DIST_DIR),
        "--specpath",
        str(BUILD_DIR),
        str(spec_path),
    ]
    print(f"  Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        print(f"  PyInstaller failed:\n{result.stderr}")
        return result.returncode

    default_output = DIST_DIR / "nom"
    if default_output.exists() and not output_dir.exists():
        default_output.rename(output_dir)

    if not output_dir.exists():
        print(f"  PyInstaller 未产出预期目录: {output_dir}")
        return 1

    glibc_build = "N/A"
    if platform_tag != WINDOWS_TAG:
        actual_glibc = read_glibc_version()
        if actual_glibc is None:
            print("  无法读取 glibc 版本，无法生成 BUILD-INFO", file=sys.stderr)
            return 1
        glibc_build = _format_version(actual_glibc)

    try:
        build_info = generate_build_info(platform_tag, glibc_build)
    except RuntimeError as exc:
        print(f"  BUILD-INFO 生成失败：{exc}", file=sys.stderr)
        return 1
    (output_dir / "BUILD-INFO.txt").write_text(build_info, encoding="utf-8")

    exe_path = output_dir / exe_name
    sha256 = compute_sha256(exe_path) if exe_path.exists() else "N/A"
    (output_dir / "BUILD-INFO.sha256").write_text(f"{sha256}  {exe_name}\n", encoding="utf-8")

    size_mb = tree_size(output_dir) / 1024 / 1024
    if size_mb > MAX_ARTIFACT_MB:
        print(
            f"  产物体积 {size_mb:.1f}MB 超过 C-PKG-04 上限 {MAX_ARTIFACT_MB}MB",
            file=sys.stderr,
        )
        return 1

    tar_path = DIST_DIR / f"nom-{version}-{platform_tag}.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(output_dir, arcname=f"nom-{version}-{platform_tag}")

    print(f"  Output: {output_dir}")
    print(f"  Archive: {tar_path}")
    print(f"  Size: {size_mb:.1f} MB")
    print(f"  SHA256: {sha256}")

    return 0


def build_windows() -> int:
    """Windows onedir 构建。"""
    if platform.system().lower() != "windows":
        print("错误：--platform windows 必须在 Windows 环境执行。", file=sys.stderr)
        return 2
    return build_onedir(WINDOWS_TAG)


def build_linux() -> int:
    """Linux onedir 构建。

    必须在 glibc ≤2.28 的容器内执行；在非 Linux 或更高 glibc 环境直接拒绝，
    避免产出平台标签错误或无法运行的产物。
    """
    if sys.platform != "linux":
        print(
            "错误：--platform linux 必须在 Linux 构建环境执行（rockylinux:8 / manylinux_2_28）。",
            file=sys.stderr,
        )
        print("请在容器内运行 deploy/linux/build.sh。", file=sys.stderr)
        return 2
    try:
        ensure_glibc_floor()
    except RuntimeError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    return build_onedir(get_platform_tag())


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
    return build_linux()


if __name__ == "__main__":
    raise SystemExit(main())
