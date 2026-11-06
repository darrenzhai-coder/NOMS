"""scripts/check_release_version.py 的契约测试（A-05）。

发布作业在两个平台上都要执行版本一致性检查（C-DOC-03），
这里只验证纯逻辑，不触碰真实仓库 tag。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT_PY = Path(__file__).resolve().parents[2] / "scripts" / "check_release_version.py"


def _load_script_module():
    spec = importlib.util.spec_from_file_location("nom_check_release_version", SCRIPT_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release_version = _load_script_module()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("refs/tags/v0.1.0", "0.1.0"),
        ("refs/tags/0.1.0", "0.1.0"),
        ("v1.2.3", "1.2.3"),
        ("0.1.0", "0.1.0"),
        ("  refs/tags/v2.0.0  ", "2.0.0"),
    ],
)
def test_normalize_tag(raw: str, expected: str) -> None:
    assert release_version.normalize_tag(raw) == expected


def test_check_version_match(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release_version, "package_version", lambda _name: "0.1.0")
    ok, message = release_version.check_version("refs/tags/v0.1.0")
    assert ok is True
    assert "版本一致" in message


def test_check_version_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release_version, "package_version", lambda _name: "0.1.0")
    ok, message = release_version.check_version("v0.2.0")
    assert ok is False
    assert "tag=0.2.0" in message
    assert "package=0.1.0" in message


def test_check_version_rejects_empty_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release_version, "package_version", lambda _name: "0.1.0")
    ok, message = release_version.check_version("")
    assert ok is False
    assert "tag 为空" in message


def test_main_returns_two_when_package_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise(_name: str) -> str:
        raise release_version.PackageNotFoundError

    monkeypatch.setattr(release_version, "package_version", _raise)
    assert release_version.main(["--tag", "v0.1.0", "--distribution", "nom-missing"]) == 2


def test_main_returns_zero_on_match(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release_version, "package_version", lambda _name: "0.1.0")
    assert release_version.main(["--tag", "refs/tags/v0.1.0"]) == 0
