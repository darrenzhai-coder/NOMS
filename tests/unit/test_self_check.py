"""自检汇总逻辑的单元测试。"""

from __future__ import annotations

import pytest

from nom.application.self_check import CheckItem, summarize

pytestmark = pytest.mark.unit


def test_report_is_ok_when_all_items_pass() -> None:
    report = summarize([CheckItem("config", True, "ok"), CheckItem("locale", True, "UTF-8")])
    assert report.ok is True
    assert report.failures == ()


def test_failures_are_reported() -> None:
    report = summarize(
        [
            CheckItem("config", True, "ok"),
            CheckItem("data_dir", False, "不可写"),
        ]
    )
    assert report.ok is False
    assert [item.name for item in report.failures] == ["data_dir"]


def test_items_are_sorted_by_fixed_order() -> None:
    report = summarize(
        [
            CheckItem("locale", True, "UTF-8"),
            CheckItem("data_dir", True, "/data"),
            CheckItem("config", True, "ok"),
        ]
    )
    assert [item.name for item in report.items] == ["config", "data_dir", "locale"]


def test_as_dict_is_serializable() -> None:
    data = summarize([CheckItem("config", True, "ok")]).as_dict()
    assert data["ok"] is True
    assert isinstance(data["items"], list)
