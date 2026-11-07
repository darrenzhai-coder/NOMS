#!/usr/bin/env python
"""F-DATA-03 仿真数据集生成 CLI（首版仅 ``kind: normal``）。

用法::

    python scripts/gen_dataset.py --scenario datasets/scenarios/normal_pump.yaml \
        --out-dir datasets/generated

产物：``<out-dir>/<scenario_id>.parquet``、``schema.json``、``manifest.json``；
``--quality-dir`` 指向 sidecar 目录，由质量门写入，生成器仅创建目录。
首版仅支持单场景。

退出码：0 成功；1 参数/解析/生成失败。
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml

from nom import bootstrap
from nom.domain.dataset import QUALITY_VALUES
from nom.domain.scenario import Metric, ScenarioKind, ScenarioSpec, SensorSpec
from nom.ports.dataset_writer import validate_scenario_id

__all__ = ["main"]

_REPO_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_SCENARIOS_DIR = _REPO_ROOT / "datasets" / "scenarios"
_DEFAULT_OUT_DIR = _REPO_ROOT / "datasets" / "generated"


class ScenarioError(ValueError):
    """场景 YAML 不满足首版生成约束。"""


@dataclass(frozen=True, slots=True)
class LoadedScenario:
    """从 YAML 解析出的生成输入。"""

    spec: ScenarioSpec
    epoch_start: datetime
    seed: int
    quality: str


def parse_epoch_start(raw: object) -> datetime:
    """解析场景 YAML 的 UTC ISO 8601 时间；无时区直接报错。"""
    if not isinstance(raw, str) or not raw:
        raise ScenarioError("epoch_start 必须为 UTC ISO 8601 字符串")
    text = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        value = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ScenarioError(f"epoch_start 无法解析：{raw!r}") from exc
    if value.tzinfo is None or value.utcoffset() is None:
        raise ScenarioError("epoch_start 必须带时区（示例：2026-01-01T00:00:00Z）")
    return value.astimezone(UTC)


def _required(raw: dict[str, object], key: str, path: Path) -> object:
    if key not in raw:
        raise ScenarioError(f"场景缺少字段 {key}：{path}")
    return raw[key]


def _parse_sensor(raw: object) -> SensorSpec:
    if not isinstance(raw, dict):
        raise ScenarioError("sensors 的每个元素必须为映射")
    if "baseline" not in raw:
        metric_hint = raw.get("metric", "<unknown>")
        raise ScenarioError(
            f"sensor {metric_hint!r} 缺少 baseline；"
            "首版禁止使用代码量程中点，baseline 必须由场景 YAML 显式声明"
        )
    try:
        metric = Metric(str(_required(raw, "metric", Path("<sensor>"))))
        sampling = int(_required(raw, "sampling_interval_seconds", Path("<sensor>")))
        amplitude = float(_required(raw, "noise_amplitude", Path("<sensor>")))
        noise_seed = int(_required(raw, "noise_seed", Path("<sensor>")))
        baseline = float(raw["baseline"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ScenarioError(f"sensor 字段非法：{exc}") from exc
    return SensorSpec.from_metric(
        metric,
        sampling_interval_seconds=sampling,
        noise_amplitude=amplitude,
        noise_seed=noise_seed,
        baseline=baseline,
    )


def load_scenario(path: Path) -> LoadedScenario:
    """读取并校验场景 YAML；首版只接受 ``kind: normal``。"""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ScenarioError(f"无法读取场景文件 {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ScenarioError(f"场景 YAML 解析失败 {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ScenarioError(f"场景 YAML 顶层必须为映射：{path}")

    try:
        kind = ScenarioKind(str(_required(raw, "kind", path)))
    except ValueError as exc:
        raise ScenarioError(f"未知场景类型：{raw.get('kind')!r}") from exc
    if kind != ScenarioKind.NORMAL:
        raise ScenarioError(f"首版仅支持 kind=normal，实际为 {kind.value}：{path}")

    sensors_raw = raw.get("sensors")
    if not isinstance(sensors_raw, list) or not sensors_raw:
        raise ScenarioError("sensors 至少需要 1 个")
    sensors = tuple(_parse_sensor(item) for item in sensors_raw)

    params_raw = raw.get("params") or {}
    if not isinstance(params_raw, dict):
        raise ScenarioError("params 必须为映射")
    try:
        params = {str(key): float(value) for key, value in params_raw.items()}
        spec = ScenarioSpec(
            id=str(_required(raw, "id", path)),
            kind=kind,
            name_zh=str(_required(raw, "name_zh", path)),
            description=str(_required(raw, "description", path)),
            equipment_model=str(_required(raw, "equipment_model", path)),
            duration_seconds=int(_required(raw, "duration_seconds", path)),
            fault_mode_code=raw.get("fault_mode_code"),
            sensors=sensors,
            params=params,
        )
        seed = int(_required(raw, "seed", path))
    except (TypeError, ValueError) as exc:
        raise ScenarioError(f"场景字段非法：{exc}") from exc

    # id 会用于产物文件名前缀，必须在解析后立即校验（M-05）。
    try:
        validate_scenario_id(spec.id)
    except ValueError as exc:
        raise ScenarioError(str(exc)) from exc

    quality = str(raw.get("quality", "good"))
    if quality not in QUALITY_VALUES:
        raise ScenarioError(f"quality 非法：{quality!r}，允许值：{sorted(QUALITY_VALUES)}")

    return LoadedScenario(
        spec=spec,
        epoch_start=parse_epoch_start(_required(raw, "epoch_start", path)),
        seed=seed,
        quality=quality,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="生成 F-DATA-03 仿真数据集（首版仅 normal 场景）"
    )
    parser.add_argument(
        "--scenario",
        action="append",
        default=None,
        metavar="PATH",
        help="场景 YAML，可多次指定；缺省扫描 datasets/scenarios/*.yaml",
    )
    parser.add_argument(
        "--out-dir",
        default=str(_DEFAULT_OUT_DIR),
        metavar="DIR",
        help="产物输出目录（默认 datasets/generated）",
    )
    parser.add_argument(
        "--quality-dir",
        default=None,
        metavar="DIR",
        help=(
            "质量位 sidecar 目录（由质量门写入，生成器仅创建目录）；"
            "缺省为输出目录同级的 quality/"
        ),
    )
    parser.add_argument(
        "--schema-version",
        default="1.0.0",
        metavar="VER",
        help="数据集 schema 版本（默认 1.0.0）",
    )
    return parser


def _resolve_scenario_paths(values: list[str] | None) -> list[Path]:
    if values:
        return [Path(item) for item in values]
    return sorted(_DEFAULT_SCENARIOS_DIR.glob("*.yaml"))


def _resolve_quality_dir(out_dir: Path, explicit: str | None) -> Path:
    """质量位 sidecar 目录：显式优先，否则取输出目录同级的 ``quality/``（M-06）。"""
    if explicit:
        return Path(explicit)
    return out_dir.resolve().parent / "quality"


def _display(path: Path) -> str:
    """尽量输出相对当前工作目录的路径。"""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    out_dir = Path(args.out_dir)
    try:
        paths = _resolve_scenario_paths(args.scenario)
        if not paths:
            print(f"[FAIL] 未找到场景 YAML：{_DEFAULT_SCENARIOS_DIR}", file=sys.stderr)
            return 1
        if len(paths) > 1:
            listed = ", ".join(str(item) for item in paths)
            raise ScenarioError(
                f"首版仅支持单场景，实际解析到 {len(paths)} 个（{listed}）；"
                "多场景布局待确认"
            )

        loaded = load_scenario(paths[0])
        quality_dir = _resolve_quality_dir(out_dir, args.quality_dir)
        if quality_dir.resolve() == out_dir.resolve():
            raise ScenarioError("--quality-dir 不能与 --out-dir 相同")

        generate = bootstrap.build_dataset_generation()
        writer = bootstrap.build_dataset_writer(schema_version=args.schema_version)
        dataset = generate(
            loaded.spec,
            loaded.seed,
            epoch_start=loaded.epoch_start,
            quality=loaded.quality,
            schema_version=args.schema_version,
        )
        result = writer.write(dataset, loaded.spec, out_dir)
        quality_dir.mkdir(parents=True, exist_ok=True)

        print(
            f"[OK] scenario={loaded.spec.id} points={result.total_rows} "
            f"out={_display(out_dir)}"
        )
        for digest in result.files:
            print(
                f"  {_display(out_dir / digest.path)}  "
                f"sha256={digest.sha256}  rows={digest.rows}"
            )
        manifest_path = out_dir / "manifest.json"
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        print(f"  {_display(manifest_path)}  sha256={manifest_sha}  rows=0")
        print(f"[OK] quality_dir={_display(quality_dir)}（仅创建目录，由质量门写入）")
    except (ScenarioError, OSError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())