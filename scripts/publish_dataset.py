#!/usr/bin/env python
"""D-08 数据集发布 CLI（ADR-0007 §6）。

把生成侧 ``datasets/generated`` 的单场景产物发布到运行侧时序目录，
供 ``ReplayDataSource`` 按 ``<equipment_id>.parquet`` 消费。

用法::

    python scripts/publish_dataset.py \
        --source-dir datasets/generated \
        --target-dir <DATA_DIR>/ts

默认拒绝覆盖目标文件；确需覆盖时显式加 ``--force``。

退出码：0 成功；1 参数/清单/覆盖冲突。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nom import bootstrap

__all__ = ["main"]

_DEFAULT_SOURCE_DIR = Path(__file__).resolve().parents[1] / "datasets" / "generated"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="发布单场景数据集到运行侧时序目录")
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=_DEFAULT_SOURCE_DIR,
        help="生成侧目录（含 manifest.json/schema.json/<scenario_id>.parquet）",
    )
    parser.add_argument(
        "--target-dir",
        type=Path,
        required=True,
        help="运行侧时序目录（通常为 <DATA_DIR>/ts）",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="允许覆盖已存在的目标文件",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    publisher = bootstrap.build_dataset_publisher()
    try:
        result = publisher.publish(
            args.source_dir,
            args.target_dir,
            force=args.force,
        )
    except (OSError, ValueError) as exc:
        print(f"发布失败：{exc}", file=sys.stderr)
        return 1

    print(
        f"已发布 scenario_id={result.scenario_id} "
        f"equipment_id={result.equipment_id} -> {result.target_parquet}"
    )
    if result.target_schema is not None:
        print(f"schema -> {result.target_schema}")
    if result.overwritten:
        print("注意：目标文件已被 --force 覆盖")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
