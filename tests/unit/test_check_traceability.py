"""scripts/check_traceability.py 的纯函数与退出码契约测试（G01）。

不启动服务、不联网；只验证矩阵解析、归属判定与退出码。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPT_PY = Path(__file__).resolve().parents[2] / "scripts" / "check_traceability.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("nom_check_traceability", SCRIPT_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass 需要模块已在 sys.modules 中，否则解析注解时会取到 None。
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


trace = _load_module()

MATRIX = """# 矩阵

| 条款 | 原文要点 | 类型 | 归属 | 现状 | 证据 |
|---|---|---|---|---|---|
| 6.1.1.1 | 示例 | 应 | F-DASH-01 | 部分 | 有 |
| 6.1.1.2 | 示例 | 应 | 待确认（无编号） | 不满足 | 无 |
| 6.1.1.3 | 示例 | 宜 | 待确认 | 部分 | 无 |
| 6.1.1.4 | 示例 | 应 | 非软件（承担方：业主） | 不涉及 | — |

## 统计

| 项 | 数量 |
|---|---|
| 应条款 | 3 |
"""

SPEC = """# 文档

### 3.1 功能总表

| 编号 | 功能 |
|---|---|
| F-DASH-01 | 首页 |
| F-SYS-05 | 备份 |

### 3.2 其他

F-OLD-99 不属于功能总表。
"""

EXCEPTIONS = """# 台账

### E-01 健康预测

内容。

### E-02 维修决策

内容。
"""


def test_clause_regex_accepts_and_rejects() -> None:
    assert trace.CLAUSE_RE.match("6.1.1.1")
    assert trace.CLAUSE_RE.match("7.4.2")
    assert trace.CLAUSE_RE.match("9.2.4")
    assert not trace.CLAUSE_RE.match("10.1")
    assert not trace.CLAUSE_RE.match("统计")
    assert not trace.CLAUSE_RE.match("6.1.1.1.1")


def test_is_mandatory() -> None:
    assert trace.is_mandatory("应")
    assert trace.is_mandatory("应（含宜/可）")
    assert not trace.is_mandatory("宜")
    assert not trace.is_mandatory("描述")


def test_parse_matrix_skips_non_clause_rows() -> None:
    rows = trace.parse_matrix(MATRIX)
    assert [row.article for row in rows] == ["6.1.1.1", "6.1.1.2", "6.1.1.3", "6.1.1.4"]
    assert rows[1].owner == "待确认（无编号）"


def test_extract_f_ids() -> None:
    assert trace.extract_f_ids("F-SYS-05 + 待补 F（G08）") == ["F-SYS-05"]
    assert trace.extract_f_ids("F-SYS-05 + F-SYS-05") == ["F-SYS-05"]


def test_find_bad_fragments() -> None:
    assert trace.find_bad_fragments("待补 F-RBAC（G03）") == ["F-RBAC"]
    assert trace.find_bad_fragments("待补 F（G03）") == []
    assert trace.find_bad_fragments("F-DASH-01 + F-SYS-05") == []


def test_parse_spec_function_ids_stops_at_next_section() -> None:
    ids = trace.parse_spec_function_ids(SPEC)
    assert ids == {"F-DASH-01", "F-SYS-05"}
    assert "F-OLD-99" not in ids


def test_parse_exception_ids() -> None:
    assert trace.parse_exception_ids(EXCEPTIONS) == {"E-01", "E-02"}


def test_evaluate_counts_and_fails_on_pending() -> None:
    report = trace.evaluate(
        trace.parse_matrix(MATRIX),
        trace.parse_spec_function_ids(SPEC),
        trace.parse_exception_ids(EXCEPTIONS),
    )
    assert report.mandatory == 3
    assert report.owned == 2
    assert report.pending == 1
    assert report.failed == 1
    assert report.failures[0].article == "6.1.1.2"


def test_evaluate_fails_on_unknown_f_id() -> None:
    rows = trace.parse_matrix("| 6.1.1.1 | x | 应 | F-NOPE-01 | 部分 | — |\n")
    report = trace.evaluate(rows, {"F-DASH-01"}, set())
    assert any("不在主文档清单" in item.reason for item in report.failures)


def test_evaluate_fails_on_missing_exception_ledger() -> None:
    rows = trace.parse_matrix("| 6.5.1 | x | 应 | F-DASH-01 | 豁免(E-09) | — |\n")
    report = trace.evaluate(rows, {"F-DASH-01"}, {"E-01"})
    assert any("豁免编号无台账: E-09" in item.reason for item in report.failures)


def test_evaluate_flags_prefilled_code() -> None:
    rows = trace.parse_matrix("| 7.1.3 | x | 应 | 待补 F-RBAC（G03） | 不满足 | — |\n")
    report = trace.evaluate(rows, {"F-DASH-01"}, set())
    assert any("编号格式不合规: F-RBAC" in item.reason for item in report.failures)


def _write_fixture(root: Path, matrix: str, spec: str = SPEC, exc: str = EXCEPTIONS):
    matrix_path = root / "matrix.md"
    spec_path = root / "spec.md"
    exc_path = root / "exceptions.md"
    matrix_path.write_text(matrix, encoding="utf-8")
    spec_path.write_text(spec, encoding="utf-8")
    exc_path.write_text(exc, encoding="utf-8")
    return matrix_path, spec_path, exc_path


def test_main_returns_2_when_matrix_missing(tmp_path: Path) -> None:
    _, spec_path, exc_path = _write_fixture(tmp_path, MATRIX)
    missing = tmp_path / "absent.md"
    assert (
        trace.main(
            ["--matrix", str(missing), "--spec", str(spec_path), "--exceptions", str(exc_path)]
        )
        == 2
    )


def test_main_returns_0_on_clean_fixture(tmp_path: Path) -> None:
    clean = "| 6.1.1.1 | x | 应 | F-DASH-01 | 部分 | — |\n"
    matrix_path, spec_path, exc_path = _write_fixture(tmp_path, clean)
    assert (
        trace.main(
            ["--matrix", str(matrix_path), "--spec", str(spec_path), "--exceptions", str(exc_path)]
        )
        == 0
    )


def test_main_returns_1_on_pending_fixture(tmp_path: Path) -> None:
    matrix_path, spec_path, exc_path = _write_fixture(tmp_path, MATRIX)
    assert (
        trace.main(
            ["--matrix", str(matrix_path), "--spec", str(spec_path), "--exceptions", str(exc_path)]
        )
        == 1
    )
