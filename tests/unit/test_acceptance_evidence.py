"""验收证据生成脚本测试（G21 / 9.1.1~9.2.4）。

覆盖：
1. 9.1/9.2 条款映射完整（9 条）；
2. 脚本可生成 JSON 与 Markdown，且包含全部条款与免责声明；
3. 缺文件/缺条款时退出码为 1；
4. 真实仓库在本机无 fail。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PY = ROOT / "scripts" / "gen_acceptance_evidence.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("nom_gen_acceptance", SCRIPT_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gen() -> ModuleType:
    return _load()


def test_script_exists() -> None:
    assert SCRIPT_PY.is_file()


def test_clause_mapping_complete(gen: ModuleType) -> None:
    articles = [spec.article for spec in gen.CLAUSE_SPECS]
    assert articles == list(gen.ACCEPTANCE_CLAUSES)
    assert len(articles) == 9
    assert set(articles) == {
        "9.1.1",
        "9.1.2",
        "9.1.3",
        "9.1.4",
        "9.1.5",
        "9.2.1",
        "9.2.2",
        "9.2.3",
        "9.2.4",
    }


def test_each_clause_has_owner_and_files(gen: ModuleType) -> None:
    for spec in gen.CLAUSE_SPECS:
        assert spec.owner
        assert spec.files, f"{spec.article} 缺少证据文件"


def test_parse_matrix_owners(gen: ModuleType) -> None:
    text = (ROOT / "docs" / "compliance" / "gbt46129-matrix.md").read_text(encoding="utf-8")
    owners = gen.parse_acceptance_owners(text)
    assert set(owners) == set(gen.ACCEPTANCE_CLAUSES)


def test_real_repo_has_no_fail(gen: ModuleType) -> None:
    payload = gen.build_evidence(ROOT, run_commands=False, date="2026-11-10")
    assert payload["summary"]["total"] == 9
    assert payload["summary"]["fail"] == 0
    assert gen.exit_code(payload) == 0


def test_markdown_contains_clauses_and_declaration(gen: ModuleType) -> None:
    payload = gen.build_evidence(ROOT, run_commands=False, date="2026-11-10")
    markdown = gen.render_markdown(payload)
    for article in gen.ACCEPTANCE_CLAUSES:
        assert article in markdown
    assert "豁免 ≠ 符合" in markdown
    assert "不得据此宣称符合" in markdown


def test_write_outputs(gen: ModuleType, tmp_path: Path) -> None:
    payload = gen.build_evidence(ROOT, run_commands=False, date="2026-11-10")
    json_path, md_path = gen.write_outputs(tmp_path, payload)
    assert json_path.name == "evidence-2026-11-10.json"
    assert md_path.name == "rtm.md"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["scope"] == "9.1.1~9.2.4"
    assert md_path.read_text(encoding="utf-8").startswith("# 验收证据 RTM")


def test_missing_matrix_clause_returns_fail(gen: ModuleType) -> None:
    spec = gen.CLAUSE_SPECS[0]
    item = gen.evaluate_clause(ROOT, spec, matrix_owners={}, run_commands=False)
    assert item["status"] == "fail"
    assert any("矩阵未找到" in note for note in item["notes"])


def test_missing_file_returns_fail(gen: ModuleType, tmp_path: Path) -> None:
    spec = gen.CLAUSE_SPECS[0]
    item = gen.evaluate_clause(
        tmp_path,
        spec,
        matrix_owners={spec.article: spec.owner},
        run_commands=False,
    )
    assert item["status"] == "fail"


def test_exit_code(gen: ModuleType) -> None:
    assert gen.exit_code({"summary": {"fail": 0}}) == 0
    assert gen.exit_code({"summary": {"fail": 1}}) == 1


def test_main_help(gen: ModuleType) -> None:
    with pytest.raises(SystemExit) as exc:
        gen.main(["--help"])
    assert exc.value.code == 0
