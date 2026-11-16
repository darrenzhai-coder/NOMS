"""导出只读数据服务的 OpenAPI 契约（F-DATA-02、ADR-0016 §4）。

用法：

    python scripts/export_openapi.py            # 写出 docs/api/openapi-v1.json
    python scripts/export_openapi.py --check    # 仅校验仓库基线是否最新（退出码 0/1）
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from fastapi import FastAPI  # noqa: E402

from nom import __version__  # noqa: E402
from nom.api.routes.readonly_data import create_readonly_data_router  # noqa: E402
from nom.application.readonly_data_service import ReadonlyDataService  # noqa: E402
from nom.ports.readonly_data import (  # noqa: E402
    EquipmentRecord,
    QualityRecord,
    TimeSeriesPoint,
)

DEFAULT_OUT = _ROOT / "docs" / "api" / "openapi-v1.json"


class _EmptyRepository:
    """只用于生成 schema 的空仓储，不执行任何 I/O。"""

    def list_equipment(
        self,
        *,
        system_id: str | None,
        code: str | None,
        name: str | None,
        offset: int,
        limit: int,
    ) -> tuple[tuple[EquipmentRecord, ...], int]:
        return (), 0

    def get_equipment(self, equipment_id: str) -> EquipmentRecord | None:
        return None

    def query_time_series(
        self,
        *,
        equipment_id: str,
        sensor_ids: tuple[str, ...],
        start: datetime,
        end: datetime,
        offset: int,
        limit: int,
    ) -> tuple[tuple[TimeSeriesPoint, ...], int]:
        return (), 0

    def query_quality(
        self,
        *,
        equipment_id: str,
        sensor_id: str | None,
        start: datetime,
        end: datetime,
        offset: int,
        limit: int,
    ) -> tuple[tuple[QualityRecord, ...], int]:
        return (), 0


def build_app() -> FastAPI:
    """构造只含只读路由的最小应用，用于导出契约。"""
    app = FastAPI(
        title="NOM 只读数据服务",
        version=__version__,
        description="只读实时/准实时数据查询契约（GET/HEAD only）。",
    )
    app.include_router(create_readonly_data_router(ReadonlyDataService(_EmptyRepository())))
    return app


def render() -> str:
    """生成稳定序列化的 OpenAPI 文本。"""
    payload = build_app().openapi()
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="导出只读数据服务 OpenAPI 契约")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出文件路径")
    parser.add_argument("--check", action="store_true", help="仅校验基线是否最新")
    args = parser.parse_args(argv)

    content = render()
    if args.check:
        if not args.out.is_file():
            print(f"[FAIL] 契约文件不存在：{args.out}")
            return 1
        existing = args.out.read_text(encoding="utf-8")
        if existing != content:
            print(f"[FAIL] 契约文件与当前代码不一致：{args.out}")
            return 1
        print(f"[OK] 契约文件已是最新：{args.out}")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(content, encoding="utf-8")
    print(f"[OK] 已导出：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
