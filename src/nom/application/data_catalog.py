"""应用层：数据分类目录的只读汇总（F-DATA-04）。

把"声明的存储规则"与"运行侧实际观测"合并成可审计的目录报告。
本层不读文件、不连数据库，探测通过 ``DataCatalogProbe`` 端口注入。
"""

from __future__ import annotations

from dataclasses import dataclass

from nom.domain.data_classification import (
    DataClassificationCatalog,
    StorageField,
    validate_catalog,
)
from nom.ports.data_catalog import DataCatalogProbe

__all__ = [
    "CatalogEntry",
    "CatalogObjectState",
    "CatalogReport",
    "build_catalog_report",
]


@dataclass(frozen=True, slots=True)
class CatalogObjectState:
    """单个存储对象的核验结果。"""

    name: str
    observed_fields: tuple[str, ...]
    missing_required_fields: tuple[str, ...]
    detail: str


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    """一类数据的目录条目。"""

    code: str
    name: str
    storage_form: str
    locator: str
    requires_quality: bool
    declared_fields: tuple[StorageField, ...]
    objects: tuple[CatalogObjectState, ...]
    implemented: bool


@dataclass(frozen=True, slots=True)
class CatalogReport:
    """目录报告；``ok`` 表示三类规则齐备且均已在运行侧核验通过。"""

    version: str
    entries: tuple[CatalogEntry, ...]
    issues: tuple[str, ...]
    ok: bool


def build_catalog_report(
    catalog: DataClassificationCatalog,
    probe: DataCatalogProbe,
) -> CatalogReport:
    """合并声明规则与现场观测，生成目录报告。

    探测异常被收敛为问题条目而不是抛出，保证只读查询接口可用；
    但异常会在 ``issues`` 中如实登记，不静默吞掉。
    """
    issues: list[str] = list(validate_catalog(catalog))
    entries: list[CatalogEntry] = []

    for rule in catalog.rules:
        try:
            observations = probe.probe(rule)
        except Exception as exc:  # noqa: BLE001 - 只读查询不得因单类探测失败整体 500
            observations = ()
            issues.append(f"{rule.category.value}: 探测失败（{exc}）")

        required = set(rule.required_field_names())
        states: list[CatalogObjectState] = []
        for observation in observations:
            observed = set(observation.observed_fields)
            missing = tuple(sorted(required - observed))
            states.append(
                CatalogObjectState(
                    name=observation.name,
                    observed_fields=observation.observed_fields,
                    missing_required_fields=missing,
                    detail=observation.detail,
                )
            )
            if missing:
                issues.append(
                    f"{rule.category.value}/{observation.name}: 缺少必备字段 {', '.join(missing)}"
                )

        if not states:
            issues.append(f"{rule.category.value}: 未发现可核验的存储对象")

        entries.append(
            CatalogEntry(
                code=rule.category.value,
                name=rule.name,
                storage_form=rule.storage_form,
                locator=rule.locator,
                requires_quality=rule.requires_quality,
                declared_fields=rule.fields,
                objects=tuple(states),
                implemented=bool(states) and all(not s.missing_required_fields for s in states),
            )
        )

    ok = not issues and all(entry.implemented for entry in entries)
    return CatalogReport(
        version=catalog.version, entries=tuple(entries), issues=tuple(issues), ok=ok
    )
