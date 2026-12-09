#!/usr/bin/env python
"""打包脚本：PyInstaller onedir（Windows + Linux 各构建一次）。

约束: C-PKG-01 onedir / C-PKG-02 glibc ≤2.28 / C-PKG-03 BUILD-INFO.txt /
      C-PKG-04 体积 ≤150MB / C-DEP-09 构建镜像 digest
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


# 延迟导入：避免在非 Windows 环境加载 pywin32（C-PKG-07）
def _get_shortcut_creator():  # type: ignore[no-untyped-def]
    from shortcut import create_windows_shortcut

    return create_windows_shortcut


# 体积报告与 spec 生成模块（独立以控制 package.py 行数 ≤400）。
# 以文件路径加载时（测试用 importlib）脚本目录不在 sys.path，需显式补齐。
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

try:
    from _size_report import _generate_size_report, _get_largest_files
    from _spec_generator import DATA_PATTERNS, generate_spec
except ImportError:  # 独立模块缺失时降级，构建入口会检测并报错退出
    _get_largest_files = None  # type: ignore
    _generate_size_report = None  # type: ignore
    generate_spec = None  # type: ignore
    DATA_PATTERNS = []  # type: ignore[misc]

__all__ = [
    "ensure_glibc_floor",
    "get_platform_tag",
    "main",
    "parse_glibc_version",
]


REPO_ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = REPO_ROOT / "dist"
BUILD_DIR = REPO_ROOT / "build"

WINDOWS_TAG = "windows-x86_64"
MAX_ARTIFACT_MB = 340  # TBD-15（2026-11-16 拍板重定）：onedir ≤340MB；镜像 ≤600MB

GLIBC_FLOOR = (2, 28)
GLIBC_PATTERN = re.compile(r"(\d+)\.(\d+)")

# 随包资源清单见 _spec_generator.DATA_PATTERNS（本文件保持 ≤400 行）

MACHINE_ALIASES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}


def get_version() -> str:
    """从包元数据读取版本号（单一来源）。"""
    try:
        from importlib.metadata import version as _v

        return _v("nom")
    except Exception:  # noqa: BLE001
        return "26.2.1"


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
                if "__pycache__" in path.parts:
                    continue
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

    if generate_spec is None:
        print("  Spec 生成模块加载失败", file=sys.stderr)
        return 1
    spec_content = generate_spec(platform_tag, data_files, REPO_ROOT)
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

    # 生成体积校验报告（C-PKG-03/C-PKG-04）
    report_path = DIST_DIR / f"nom-{version}-{platform_tag}-size-report.txt"
    if _get_largest_files is not None and _generate_size_report is not None:
        largest_files = _get_largest_files(output_dir, top=20)
        report_content = _generate_size_report(
            output_dir, size_mb, largest_files, version, platform_tag, MAX_ARTIFACT_MB
        )
        report_path.write_text(report_content, encoding="utf-8")

    if size_mb > MAX_ARTIFACT_MB:
        print(
            f"  产物体积 {size_mb:.1f}MB 超过 C-PKG-03 上限 {MAX_ARTIFACT_MB}MB",
            file=sys.stderr,
        )
        print(f"  体积报告: {report_path}", file=sys.stderr)
        return 1

    # Windows 使用 zip 格式；Linux 使用 tar.gz
    if platform_tag == WINDOWS_TAG:
        archive_path = DIST_DIR / f"nom-{version}-{platform_tag}.zip"
        import zipfile

        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for file_path in output_dir.rglob("*"):
                if file_path.is_file():
                    arcname = f"nom-{version}-{platform_tag}/{file_path.relative_to(output_dir)}"
                    zf.write(file_path, arcname)
    else:
        archive_path = DIST_DIR / f"nom-{version}-{platform_tag}.tar.gz"
        with tarfile.open(archive_path, "w:gz") as tar:
            tar.add(output_dir, arcname=f"nom-{version}-{platform_tag}")

    print(f"  Output: {output_dir}")
    print(f"  Archive: {archive_path}")
    print(f"  Size: {size_mb:.1f} MB")

    if platform_tag == WINDOWS_TAG:
        shortcut_ok = _get_shortcut_creator()(output_dir, exe_name)
        if not shortcut_ok:
            print("  警告：快捷方式生成失败，不影响产物", file=sys.stderr)

    print("  ✅ Build complete")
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
