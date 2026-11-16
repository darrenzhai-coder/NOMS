"""scripts/package.py 的纯函数契约测试（A-01）。

不触发真实 PyInstaller 构建；构建成功与否必须在 glibc ≤2.28 容器内验证。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

PACKAGE_PY = Path(__file__).resolve().parents[2] / "scripts" / "package.py"


def _load_package_module():
    spec = importlib.util.spec_from_file_location("nom_package_script", PACKAGE_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


package = _load_package_module()


def test_windows_platform_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(package.platform, "system", lambda: "Windows")
    monkeypatch.setattr(package.platform, "machine", lambda: "AMD64")
    assert package.get_platform_tag() == "windows-x86_64"


def test_linux_platform_tag_matches_deployment_docs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """产物标签必须与 DEPLOYMENT.md / smoke_test.py 一致。"""
    monkeypatch.setattr(package.platform, "system", lambda: "Linux")
    monkeypatch.setattr(package.platform, "machine", lambda: "x86_64")
    assert package.get_platform_tag() == "x86_64-linux-gnu"


def test_parse_glibc_version() -> None:
    assert package.parse_glibc_version("ldd (GNU libc) 2.28\n") == (2, 28)
    assert package.parse_glibc_version("glibc 2.17") == (2, 17)
    assert package.parse_glibc_version("no version here") is None


def test_ensure_glibc_floor_rejects_newer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(package, "read_glibc_version", lambda: (2, 39))
    with pytest.raises(RuntimeError, match="高于基线"):
        package.ensure_glibc_floor()


def test_ensure_glibc_floor_accepts_baseline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(package, "read_glibc_version", lambda: (2, 28))
    package.ensure_glibc_floor()


def test_ensure_glibc_floor_rejects_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(package, "read_glibc_version", lambda: None)
    with pytest.raises(RuntimeError, match="无法读取"):
        package.ensure_glibc_floor()


def test_build_linux_refuses_on_non_linux(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(package.sys, "platform", "win32")
    assert package.build_linux() == 2


def test_build_info_windows_has_no_placeholders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_SHA", "abc123")
    info = package.generate_build_info("windows-x86_64")
    assert "glibc_minimum=N/A" in info
    assert "glibc_build=N/A" in info
    assert "commit_sha=abc123" in info
    assert "builder_image=native-windows" in info
    assert "unknown" not in info


def test_build_info_linux_records_actual_glibc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_SHA", "abc123")
    monkeypatch.setenv("BUILDER_IMAGE", "rockylinux:8")
    monkeypatch.setenv("BUILDER_DIGEST", "sha256:deadbeef")
    info = package.generate_build_info("x86_64-linux-gnu", "2.28")
    assert "glibc_minimum=2.28" in info
    assert "glibc_build=2.28" in info
    assert "builder_image=rockylinux:8" in info
    assert "builder_digest=sha256:deadbeef" in info


def test_build_info_linux_requires_builder_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    monkeypatch.setenv("NOM_COMMIT_SHA", "abc123")
    monkeypatch.delenv("BUILDER_IMAGE", raising=False)
    monkeypatch.delenv("BUILDER_DIGEST", raising=False)
    with pytest.raises(RuntimeError, match="BUILDER"):
        package.generate_build_info("x86_64-linux-gnu", "2.28")


def test_commit_sha_falls_back_to_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    monkeypatch.delenv("NOM_COMMIT_SHA", raising=False)
    assert len(package.get_commit_sha()) >= 7


def test_spec_uses_absolute_entry() -> None:
    spec = package.generate_spec("x86_64-linux-gnu", [])
    entry = str(package.REPO_ROOT / "src" / "nom" / "__main__.py")
    assert entry in spec


def test_spec_packages_alembic_migrations() -> None:
    """M4-01-BUG：spec 的 datas 必须含 alembic 目录（env.py + versions/*.py）。"""
    data_files = package.collect_data_files()
    spec = package.generate_spec("windows-x86_64", data_files)

    alembic_sources = [
        src.replace("\\", "/") for src, _dest in data_files if "alembic" in Path(src).parts
    ]
    assert any(path.endswith("alembic/env.py") for path in alembic_sources)
    assert any("alembic/versions/" in path for path in alembic_sources)

    for src, dest in data_files:
        if "alembic" in Path(src).parts:
            assert f"(r'{src}', r'{dest}')" in spec
