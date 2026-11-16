"""容量估算脚本（F-SYS-13 部分、ADR-0018、GB/T 46129 7.4.2.7/9.1.4）。

按 D8 规模估算存储/内存/CPU，并可与实测数据目录占用比较：

    python scripts/capacity_model.py --help
    python scripts/capacity_model.py --measured-dir <data_dir>
    python scripts/capacity_model.py --measured-gb 123.4

实测偏差 >= 20% 时退出码 2；未提供实测时标记 pending 并退出 0。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from nom.domain.capacity_model import (  # noqa: E402
    CapacityInputs,
    bytes_to_gb,
    compare_measured,
    estimate,
)

_DEFAULT_TOLERANCE = 0.20


def directory_bytes(path: Path) -> int:
    """统计目录实际占用（只读；无权限项跳过）。"""
    if not path.exists():
        return 0
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="按 D8 参数估算容量，并与实测占用比较（偏差 >=20% 退出码 2）"
    )
    parser.add_argument("--equipment", type=int, default=2000, help="设备数（默认 2000）")
    parser.add_argument("--sensors", type=int, default=20000, help="测点数（默认 20000）")
    parser.add_argument("--retention-days", type=int, default=540, help="保留天数（默认 540）")
    parser.add_argument("--users", type=int, default=30, help="并发用户数（默认 30）")
    parser.add_argument("--sample-interval", type=float, default=10.0, help="采样周期秒（默认 10）")
    parser.add_argument(
        "--bytes-per-sample", type=float, default=12.0, help="单样本字节估算（默认 12）"
    )
    parser.add_argument("--measured-dir", type=Path, default=None, help="实测数据目录，统计其占用")
    parser.add_argument(
        "--measured-gb", type=float, default=None, help="直接给定实测存储 GiB，优先于目录"
    )
    parser.add_argument(
        "--tolerance", type=float, default=_DEFAULT_TOLERANCE, help="偏差容限（默认 0.20）"
    )
    parser.add_argument("--out", type=Path, default=None, help="可选：把 JSON 写入文件")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    inputs = CapacityInputs(
        equipment_count=args.equipment,
        sensor_count=args.sensors,
        retention_days=args.retention_days,
        concurrent_users=args.users,
        sample_interval_seconds=args.sample_interval,
        bytes_per_sample=args.bytes_per_sample,
    )
    result = estimate(inputs)

    measured_gb: float | None = args.measured_gb
    measured_source = "argument"
    if measured_gb is None and args.measured_dir is not None:
        measured_gb = bytes_to_gb(directory_bytes(args.measured_dir))
        measured_source = str(args.measured_dir)
    if measured_gb is None:
        measured_source = "pending"

    comparison = compare_measured(
        result.storage_gb,
        measured_gb,
        tolerance=args.tolerance,
    )
    payload = result.to_dict()
    payload["measured"] = {
        "source": measured_source,
        **comparison.to_dict(),
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    print(text)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")

    if comparison.pending:
        return 0
    return 0 if comparison.within_tolerance else 2


if __name__ == "__main__":
    raise SystemExit(main())
