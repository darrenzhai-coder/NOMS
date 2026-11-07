"""数据分类领域模型与配置加载测试（F-DATA-04）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom.adapters.data_classification_loader import (
    DataClassificationConfigError,
    load_data_classification,
)
from nom.domain.data_classification import (
    DataCategory,
    DataClassificationCatalog,
    StorageField,
    StorageObjectObservation,
    StorageRule,
    validate_catalog,
)

pytestmark = pytest.mark.unit

_QUALITY_VALUES = ("good", "suspect", "bad", "missing", "unknown")


def _field(
    name: str,
    *,
    data_type: str = "TEXT",
    required: bool = True,
    allowed: tuple[str, ...] = (),
) -> StorageField:
    return StorageField(
        name=name,
        data_type=data_type,
        required=required,
        allowed_values=allowed,
    )


def _rule(
    category: DataCategory,
    fields: tuple[StorageField, ...],
    *,
    requires_quality: bool = False,
) -> StorageRule:
    return StorageRule(
        category=category,
        name=f"{category.value}-name",
        storage_form="form",
        locator="<data_dir>/x",
        scope=("x",),
        fields=fields,
        requires_quality=requires_quality,
    )


def _catalog(
    *,
    time_series_quality: tuple[str, ...] = _QUALITY_VALUES,
    time_series_quality_required: bool = True,
) -> DataClassificationCatalog:
    return DataClassificationCatalog(
        version="1.0.0",
        rules=(
            _rule(
                DataCategory.TIME_SERIES,
                (
                    _field("equipment_id"),
                    _field(
                        "quality",
                        allowed=time_series_quality,
                        required=time_series_quality_required,
                    ),
                ),
                requires_quality=True,
            ),
            _rule(DataCategory.STRUCTURED, (_field("id"), _field("created_at"))),
            _rule(DataCategory.UNSTRUCTURED, (_field("sha256"),)),
        ),
    )


def test_valid_catalog_has_no_issues() -> None:
    assert validate_catalog(_catalog()) == ()


def test_catalog_rule_lookup_and_categories() -> None:
    catalog = _catalog()
    assert catalog.rule_for(DataCategory.STRUCTURED) is not None
    assert catalog.categories() == (
        DataCategory.TIME_SERIES,
        DataCategory.STRUCTURED,
        DataCategory.UNSTRUCTURED,
    )


def test_missing_category_is_reported() -> None:
    catalog = DataClassificationCatalog(
        version="1.0.0",
        rules=(_rule(DataCategory.STRUCTURED, (_field("id"),)),),
    )
    issues = validate_catalog(catalog)
    assert any("time_series" in issue for issue in issues)
    assert any("unstructured" in issue for issue in issues)


def test_quality_allowed_values_must_match_domain() -> None:
    catalog = _catalog(time_series_quality=("good", "bad"))
    issues = validate_catalog(catalog)
    assert any("quality 取值域" in issue for issue in issues)


def test_quality_field_must_be_required() -> None:
    catalog = _catalog(time_series_quality_required=False)
    issues = validate_catalog(catalog)
    assert any("quality 必须为必备字段" in issue for issue in issues)


def test_rule_requires_quality_field_when_declared() -> None:
    with pytest.raises(ValueError, match="未定义 quality 字段"):
        _rule(DataCategory.TIME_SERIES, (_field("equipment_id"),), requires_quality=True)


def test_invalid_field_name_rejected() -> None:
    with pytest.raises(ValueError, match="非法字段名"):
        _field("EquipmentId")


def test_duplicate_field_rejected() -> None:
    with pytest.raises(ValueError, match="字段存在重复"):
        _rule(DataCategory.STRUCTURED, (_field("id"), _field("id")))


def test_catalog_rejects_duplicate_category() -> None:
    with pytest.raises(ValueError, match="重复分类"):
        DataClassificationCatalog(
            version="1.0.0",
            rules=(
                _rule(DataCategory.STRUCTURED, (_field("id"),)),
                _rule(DataCategory.STRUCTURED, (_field("id"),)),
            ),
        )


def test_observation_rejects_empty_name() -> None:
    with pytest.raises(ValueError, match="名称不能为空"):
        StorageObjectObservation(name="", observed_fields=())


def test_load_real_config_covers_three_categories() -> None:
    path = Path(__file__).resolve().parents[2] / "config" / "data-classification.yaml"
    catalog = load_data_classification(path)
    assert catalog.version == "1.0.0"
    assert set(catalog.categories()) == set(DataCategory)
    time_series = catalog.rule_for(DataCategory.TIME_SERIES)
    assert time_series is not None
    assert time_series.requires_quality is True
    quality = time_series.field_for("quality")
    assert quality is not None
    assert set(quality.allowed_values) == set(_QUALITY_VALUES)


def test_loader_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(DataClassificationConfigError, match="不存在"):
        load_data_classification(tmp_path / "missing.yaml")


def test_loader_rejects_unknown_key(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(
        "data_classification:\n  version: '1.0.0'\n  unexpected: true\n  categories: []\n",
        encoding="utf-8",
    )
    with pytest.raises(DataClassificationConfigError, match="未知键"):
        load_data_classification(path)


def test_loader_rejects_unknown_category_code(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(
        "data_classification:\n"
        "  version: '1.0.0'\n"
        "  categories:\n"
        "    - code: stream\n"
        "      name: 流数据\n"
        "      storage_form: file\n"
        "      locator: x\n"
        "      scope: [x]\n"
        "      fields:\n"
        "        - name: id\n"
        "          type: TEXT\n",
        encoding="utf-8",
    )
    with pytest.raises(DataClassificationConfigError, match="非法"):
        load_data_classification(path)
