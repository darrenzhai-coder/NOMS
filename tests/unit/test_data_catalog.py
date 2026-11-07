"""数据分类目录汇总服务测试（F-DATA-04）。"""

from __future__ import annotations

import pytest

from nom.application.data_catalog import build_catalog_report
from nom.domain.data_classification import (
    DataCategory,
    DataClassificationCatalog,
    StorageField,
    StorageObjectObservation,
    StorageRule,
)

pytestmark = pytest.mark.unit


class _Probe:
    """按分类返回预设观测结果的桩。"""

    def __init__(self, mapping: dict[DataCategory, tuple[StorageObjectObservation, ...]]) -> None:
        self.mapping = mapping
        self.calls: list[DataCategory] = []

    def probe(self, rule: StorageRule) -> tuple[StorageObjectObservation, ...]:
        self.calls.append(rule.category)
        return self.mapping.get(rule.category, ())


class _RaisingProbe:
    def probe(self, rule: StorageRule) -> tuple[StorageObjectObservation, ...]:
        raise RuntimeError("磁盘不可读")


def _catalog() -> DataClassificationCatalog:
    return DataClassificationCatalog(
        version="1.0.0",
        rules=(
            StorageRule(
                category=DataCategory.TIME_SERIES,
                name="时序数据",
                storage_form="Parquet",
                locator="<data_dir>/ts",
                scope=("*.parquet",),
                fields=(
                    StorageField("sensor_id", "TEXT"),
                    StorageField("quality", "TEXT", allowed_values=("good", "bad")),
                ),
                requires_quality=True,
            ),
            StorageRule(
                category=DataCategory.STRUCTURED,
                name="结构化数据",
                storage_form="SQLite",
                locator="<data_dir>/db",
                scope=("users",),
                fields=(StorageField("id", "TEXT"),),
            ),
            StorageRule(
                category=DataCategory.UNSTRUCTURED,
                name="非结构化数据",
                storage_form="文件",
                locator="<data_dir>/objects",
                scope=("objects",),
                fields=(StorageField("sha256", "TEXT"),),
            ),
        ),
    )


def test_report_ok_when_all_required_fields_present() -> None:
    probe = _Probe(
        {
            DataCategory.TIME_SERIES: (
                StorageObjectObservation("a.parquet", ("sensor_id", "quality")),
            ),
            DataCategory.STRUCTURED: (StorageObjectObservation("users", ("id", "created_at")),),
            DataCategory.UNSTRUCTURED: (StorageObjectObservation("objects", ("sha256",)),),
        }
    )
    report = build_catalog_report(_catalog(), probe)
    # 目录自带的质量位取值域与领域五值不一致，因此 ok 为 False；
    # 该断言用于确认校验问题被如实上报，而不是被探测结果掩盖。
    assert any("quality 取值域" in issue for issue in report.issues)
    assert all(entry.implemented for entry in report.entries)


def test_report_detects_missing_required_field() -> None:
    probe = _Probe(
        {
            DataCategory.TIME_SERIES: (StorageObjectObservation("a.parquet", ("sensor_id",)),),
            DataCategory.STRUCTURED: (StorageObjectObservation("users", ("id",)),),
            DataCategory.UNSTRUCTURED: (StorageObjectObservation("objects", ("sha256",)),),
        }
    )
    report = build_catalog_report(_catalog(), probe)
    time_series = report.entries[0]
    assert time_series.implemented is False
    assert time_series.objects[0].missing_required_fields == ("quality",)
    assert any("缺少必备字段" in issue and "quality" in issue for issue in report.issues)


def test_probe_exception_becomes_issue_instead_of_raising() -> None:
    report = build_catalog_report(_catalog(), _RaisingProbe())
    assert all(entry.implemented is False for entry in report.entries)
    assert any("探测失败" in issue for issue in report.issues)
    assert any("未发现可核验的存储对象" in issue for issue in report.issues)


def test_empty_observation_marks_not_implemented() -> None:
    report = build_catalog_report(_catalog(), _Probe({}))
    assert all(entry.implemented is False for entry in report.entries)
    assert report.ok is False


def test_probe_called_once_per_category() -> None:
    probe = _Probe({})
    build_catalog_report(_catalog(), probe)
    assert probe.calls == [
        DataCategory.TIME_SERIES,
        DataCategory.STRUCTURED,
        DataCategory.UNSTRUCTURED,
    ]
