"""静态资源硬校验脚本的测试（C-FE-01）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_static import exact_exists, main, scan

pytestmark = pytest.mark.unit


def test_non_ascii_name_is_flagged(tmp_path: Path) -> None:
    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "图片.png").write_bytes(b"x")
    issues = scan(tmp_path)
    assert any("非 ASCII" in issue.message for issue in issues)


def test_reference_with_wrong_case_is_flagged(tmp_path: Path) -> None:
    static = tmp_path / "static"
    static.mkdir()
    (static / "App.js").write_text("console.log(1)", encoding="utf-8")
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "index.html").write_text(
        '<script src="/static/app.js"></script>', encoding="utf-8"
    )

    issues = scan(tmp_path)
    assert any("大小写" in issue.message for issue in issues)
    assert exact_exists(tmp_path, "static/App.js") is True
    assert exact_exists(tmp_path, "static/app.js") is False


def test_exact_reference_passes(tmp_path: Path) -> None:
    static = tmp_path / "static"
    static.mkdir()
    (static / "app.js").write_text("console.log(1)", encoding="utf-8")
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "index.html").write_text(
        '<script src="/static/app.js"></script>', encoding="utf-8"
    )
    assert scan(tmp_path) == []


def test_skips_when_no_assets(tmp_path: Path) -> None:
    assert main([str(tmp_path)]) == 0


def test_returns_failure_when_issues_found(tmp_path: Path) -> None:
    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "bad name.css").write_text("body{}", encoding="utf-8")
    assert main([str(tmp_path)]) == 1
