"""scripts/check_schema.py 的纯函数与退出码契约测试（G10）。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPT_PY = Path(__file__).resolve().parents[2] / "scripts" / "check_schema.py"
ROOT = Path(__file__).resolve().parents[2]


def _load_module():
    spec = importlib.util.spec_from_file_location("nom_check_schema", SCRIPT_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


schema = _load_module()

DICTIONARY = """# 字典

## 3. 必备字段

### 3.1 时序数据（time_series）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| sensor_id | TEXT | 是 | 位号 |
| observed_at | TEXT | 是 | 时间 |
| value | REAL | 是 | 值 |
| quality | TEXT | 是 | 质量位 |

### 3.2 结构化数据（structured）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| id | TEXT | 是 | 主键 |
| created_at | TEXT | 是 | 创建 |
| updated_at | TEXT | 是 | 更新 |

### 3.3 非结构化数据（unstructured）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| id | TEXT | 是 | 主键 |
| sha256 | TEXT | 是 | 摘要 |
| mime_type | TEXT | 是 | 类型 |
| storage_path | TEXT | 是 | 路径 |
| created_at | TEXT | 是 | 创建 |

## 4. 现状实体清单

| 实体 | 分类 | 存储 |
|---|---|---|
| users | structured | SQLite |
| telemetry | time_series | Parquet |
"""


def test_parse_sections() -> None:
    sections = schema.parse_sections(DICTIONARY)
    assert set(sections) == {"time_series", "structured", "unstructured"}
    assert sections["time_series"]["quality"] == "TEXT"


def test_parse_entities_skips_header() -> None:
    entities = schema.parse_entities(DICTIONARY)
    assert entities == {"users": "structured", "telemetry": "time_series"}


def test_evaluate_passes_on_complete_dictionary() -> None:
    report = schema.evaluate(schema.parse_sections(DICTIONARY), schema.parse_entities(DICTIONARY))
    assert report.failed == 0
    assert len(report.categories) == 3


def test_evaluate_fails_when_quality_missing() -> None:
    broken = DICTIONARY.replace("| quality | TEXT | 是 | 质量位 |\n", "")
    report = schema.evaluate(schema.parse_sections(broken), schema.parse_entities(broken))
    assert any("时序数据缺少必备字段: quality" in item for item in report.failures)


def test_evaluate_fails_when_category_missing() -> None:
    broken = DICTIONARY.split("### 3.3 非结构化数据")[0]
    report = schema.evaluate(schema.parse_sections(broken), schema.parse_entities(DICTIONARY))
    assert any("非结构化数据" in item for item in report.failures)


def test_evaluate_fails_on_unknown_entity_category() -> None:
    broken = DICTIONARY.replace("| users | structured | SQLite |", "| users | blob | SQLite |")
    report = schema.evaluate(schema.parse_sections(broken), schema.parse_entities(broken))
    assert any("实体分类未知: users -> blob" in item for item in report.failures)


def test_parse_code_tables_ignores_infra_tables(tmp_path: Path) -> None:
    (tmp_path / "sample.py").write_text(
        "INSERT INTO warning VALUES (1)\n"
        "SELECT * FROM read_parquet('x')\n"
        "SELECT version_num FROM alembic_version\n",
        encoding="utf-8",
    )
    assert schema.parse_code_tables(tmp_path) == {"warning"}


def test_evaluate_reports_unregistered_code_table() -> None:
    report = schema.evaluate(
        schema.parse_sections(DICTIONARY),
        schema.parse_entities(DICTIONARY),
        {"new_table"},
    )
    assert any("代码引用的表未登记: new_table" in item for item in report.failures)


def test_main_returns_2_on_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "absent.md"
    assert schema.main(["--dictionary", str(missing)]) == 2


def test_main_returns_0_on_fixture(tmp_path: Path) -> None:
    path = tmp_path / "dict.md"
    path.write_text(DICTIONARY, encoding="utf-8")
    assert schema.main(["--dictionary", str(path)]) == 0


def test_main_returns_1_on_incomplete_fixture(tmp_path: Path) -> None:
    path = tmp_path / "dict.md"
    path.write_text(DICTIONARY.replace("| quality | TEXT | 是 | 质量位 |\n", ""), encoding="utf-8")
    assert schema.main(["--dictionary", str(path)]) == 1


def test_repository_dictionary_is_consistent() -> None:
    """仓库内字典与代码引用表必须自洽（防止字典与实现漂移）。"""
    assert (
        schema.main(
            [
                "--dictionary",
                str(ROOT / "docs" / "data-dictionary.md"),
                "--code-root",
                str(ROOT / "src" / "nom"),
            ]
        )
        == 0
    )
