"""F-DATA-03 数据集生成 CLI 解析与流程测试。

覆盖：YAML 解析正例、非法 scenario.id、缺 baseline、非 normal、缺 epoch_start、
多场景拒绝、覆盖保护与 ``--quality-dir`` 目录创建。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.gen_dataset import (
    ScenarioError,
    _resolve_quality_dir,
    load_scenario,
    main,
    parse_epoch_start,
)

pytestmark = pytest.mark.unit

_YAML_TEMPLATE = """\
id: %(scenario_id)s
kind: normal
name_zh: 泵机组正常工况
description: 单元测试场景
equipment_model: PUMP
duration_seconds: 180
epoch_start: "2026-01-01T00:00:00Z"
seed: 42
quality: good
sensors:
  - metric: vibration_rms
    sampling_interval_seconds: 60
    noise_amplitude: 0.2
    noise_seed: 1001
    baseline: 2.8
params: {}
"""


def _yaml_text(scenario_id: str = "normal_pump") -> str:
    return _YAML_TEMPLATE % {"scenario_id": scenario_id}


def _write_yaml(path: Path, *, scenario_id: str = "normal_pump") -> Path:
    path.write_text(_yaml_text(scenario_id), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 解析层
# ---------------------------------------------------------------------------

def test_load_scenario_parses_fields(tmp_path: Path) -> None:
    loaded = load_scenario(_write_yaml(tmp_path / "normal_pump.yaml"))
    assert loaded.spec.id == "normal_pump"
    assert loaded.seed == 42
    assert loaded.quality == "good"
    assert loaded.epoch_start.isoformat() == "2026-01-01T00:00:00+00:00"


def test_parse_epoch_start_accepts_z_suffix() -> None:
    assert parse_epoch_start("2026-01-01T00:00:00Z").isoformat() == (
        "2026-01-01T00:00:00+00:00"
    )


def test_parse_epoch_start_rejects_naive_time() -> None:
    with pytest.raises(ScenarioError, match="时区"):
        parse_epoch_start("2026-01-01T00:00:00")


def test_load_scenario_rejects_invalid_id(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path / "bad.yaml", scenario_id="Bad/Id")
    with pytest.raises(ScenarioError, match="scenario.id"):
        load_scenario(path)


def test_load_scenario_rejects_non_normal_kind(tmp_path: Path) -> None:
    path = tmp_path / "gradual.yaml"
    path.write_text(_yaml_text().replace("kind: normal", "kind: gradual"), encoding="utf-8")
    with pytest.raises(ScenarioError, match="normal"):
        load_scenario(path)


def test_load_scenario_rejects_missing_baseline(tmp_path: Path) -> None:
    path = tmp_path / "no_baseline.yaml"
    path.write_text(_yaml_text().replace("    baseline: 2.8\n", ""), encoding="utf-8")
    with pytest.raises(ScenarioError, match="缺少 baseline"):
        load_scenario(path)


def test_load_scenario_rejects_missing_epoch_start(tmp_path: Path) -> None:
    path = tmp_path / "no_epoch.yaml"
    path.write_text(
        _yaml_text().replace('epoch_start: "2026-01-01T00:00:00Z"\n', ""),
        encoding="utf-8",
    )
    with pytest.raises(ScenarioError, match="epoch_start"):
        load_scenario(path)


# ---------------------------------------------------------------------------
# 质量位 sidecar 目录（M-06）
# ---------------------------------------------------------------------------

def test_quality_dir_defaults_to_sibling(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    assert _resolve_quality_dir(out_dir, None) == tmp_path / "quality"


def test_quality_dir_explicit_wins(tmp_path: Path) -> None:
    out_dir = tmp_path / "generated"
    explicit = tmp_path / "custom_quality"
    assert _resolve_quality_dir(out_dir, str(explicit)) == explicit


# ---------------------------------------------------------------------------
# 端到端 CLI
# ---------------------------------------------------------------------------

def test_main_generates_dataset_and_quality_dir(tmp_path: Path) -> None:
    scenario = _write_yaml(tmp_path / "normal_pump.yaml")
    out_dir = tmp_path / "generated"
    code = main(["--scenario", str(scenario), "--out-dir", str(out_dir)])
    assert code == 0
    assert (out_dir / "normal_pump.parquet").is_file()
    assert (out_dir / "schema.json").is_file()
    assert (out_dir / "manifest.json").is_file()
    assert (tmp_path / "quality").is_dir()


def test_main_is_idempotent_for_same_scenario(tmp_path: Path) -> None:
    scenario = _write_yaml(tmp_path / "normal_pump.yaml")
    out_dir = tmp_path / "generated"
    assert main(["--scenario", str(scenario), "--out-dir", str(out_dir)]) == 0
    first = (out_dir / "manifest.json").read_bytes()
    assert main(["--scenario", str(scenario), "--out-dir", str(out_dir)]) == 0
    assert (out_dir / "manifest.json").read_bytes() == first


def test_main_rejects_multiple_scenarios(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    first = _write_yaml(tmp_path / "a.yaml", scenario_id="normal_pump")
    second = _write_yaml(tmp_path / "b.yaml", scenario_id="normal_valve")
    code = main(
        [
            "--scenario",
            str(first),
            "--scenario",
            str(second),
            "--out-dir",
            str(tmp_path / "generated"),
        ]
    )
    assert code == 1
    assert "多场景布局待确认" in capsys.readouterr().err


def test_main_rejects_foreign_scenario_in_same_dir(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    out_dir = tmp_path / "generated"
    first = _write_yaml(tmp_path / "a.yaml", scenario_id="normal_pump")
    second = _write_yaml(tmp_path / "b.yaml", scenario_id="normal_valve")
    assert main(["--scenario", str(first), "--out-dir", str(out_dir)]) == 0
    code = main(["--scenario", str(second), "--out-dir", str(out_dir)])
    assert code == 1
    assert "其他场景" in capsys.readouterr().err


def test_main_rejects_quality_dir_equal_to_out_dir(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    scenario = _write_yaml(tmp_path / "normal_pump.yaml")
    out_dir = tmp_path / "generated"
    code = main(
        [
            "--scenario",
            str(scenario),
            "--out-dir",
            str(out_dir),
            "--quality-dir",
            str(out_dir),
        ]
    )
    assert code == 1
    assert "--quality-dir" in capsys.readouterr().err