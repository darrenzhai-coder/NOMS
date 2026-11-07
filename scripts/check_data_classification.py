#!/usr/bin/env python
"""数据分类与存储规则校验（F-DATA-04、GB/T 46129—2025 6.1.4.2）。

只读执行：加载 ``config/data-classification.yaml``，核验三类数据在运行侧
的存储对象与必备字段。不创建目录、不写库、不迁移。

用法::

    python scripts/check_data_classification.py
    python scripts/check_data_classification.py --data-dir <DATA_DIR> --db-path <DB>

退出码：0 全部通过；1 配置非法或存在未满足项。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nom import bootstrap
from nom.adapters.data_catalog_probe import FilesystemSqliteCatalogProbe
from nom.adapters.data_classification_loader import (
    DataClassificationConfigError,
    load_data_classification,
)
from nom.application.data_catalog import build_catalog_report

__all__ = ["main"]

_DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "data-classification.yaml"


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数。"""
    parser = argparse.ArgumentParser(description="校验数据分类与存储规则（只读）")
    parser.add_argument(
        "--config",
        type=Path,
        default=_DEFAULT_CONFIG,
        help="分类规则配置路径（默认 config/data-classification.yaml）",
    )
    parser.add_argument(
        "--app-config",
        type=Path,
        default=None,
        help="应用配置文件路径；缺省时使用内置默认配置",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="数据目录；缺省时取应用配置",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="SQLite 路径；缺省时取应用配置",
    )
    return parser


def _resolve_paths(args: argparse.Namespace) -> tuple[Path, Path]:
    """确定数据目录与数据库路径，不触发迁移。"""
    if args.data_dir is not None and args.db_path is not None:
        return args.data_dir, args.db_path

    settings = bootstrap.load_settings(config_path=args.app_config)
    platform = bootstrap.create_platform()
    data_dir = args.data_dir or settings.platform.data_dir or platform.data_dir()
    db_path = args.db_path or settings.data.db_path
    return data_dir, db_path


def _print_report(report: object) -> None:
    """打印逐类核验结果。"""
    print(f"数据分类与存储规则：v{report.version}")  # type: ignore[attr-defined]
    for entry in report.entries:  # type: ignore[attr-defined]
        mark = "OK" if entry.implemented else "FAIL"
        print(f"[{mark}] {entry.code} {entry.name}（{entry.storage_form}）")
        for obj in entry.objects:
            if obj.missing_required_fields:
                missing = ", ".join(obj.missing_required_fields)
                print(f"  - {obj.name}: 缺必备字段 {missing}")
            else:
                print(f"  - {obj.name}: 必备字段齐备（{len(obj.observed_fields)} 列）")
            if obj.detail:
                print(f"    {obj.detail}")
        if not entry.objects:
            print("  - 未发现可核验的存储对象")


def main(argv: list[str] | None = None) -> int:
    """执行校验并返回退出码。"""
    args = build_parser().parse_args(argv)
    try:
        catalog = load_data_classification(args.config)
    except DataClassificationConfigError as exc:
        print(f"分类规则配置无效：{exc}", file=sys.stderr)
        return 1

    try:
        data_dir, db_path = _resolve_paths(args)
    except Exception as exc:  # noqa: BLE001 - 路径解析失败按校验失败处理
        print(f"无法确定数据目录：{exc}", file=sys.stderr)
        return 1

    probe = FilesystemSqliteCatalogProbe(data_dir=data_dir, db_path=db_path)
    report = build_catalog_report(catalog, probe)
    _print_report(report)

    if report.ok:
        print("结果：通过")
        return 0
    print("未满足项：")
    for issue in report.issues:
        print(f"- {issue}")
    print(f"结果：不通过（{len(report.issues)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
