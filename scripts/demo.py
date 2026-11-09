#!/usr/bin/env python
"""一键演示自检脚本（M4-08 / A-06）。

启动服务 → 登录 → 逐页访问 → 打印关键演示数据摘要。
复用 scripts/smoke_test.py 的启停与登录能力，不改动业务代码。

用法::

    # 由产物自动启动、演示、退出
    python scripts/demo.py --artifact dist/nom-0.2.0-x86_64-linux-gnu --platform linux

    # 服务已在外部启动
    python scripts/demo.py --base-url http://127.0.0.1:8080 --no-auto-start

退出码：0 全部通过；1 任一项失败。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from urllib.parse import urlparse

import httpx

__all__ = ["DEMO_APIS", "main", "summarize"]

SCRIPT_DIR = Path(__file__).resolve().parent
SMOKE_PY = SCRIPT_DIR / "smoke_test.py"

# 演示摘要要展示的 API（含核心态势 + 设备 + 预警）
DEMO_APIS = [
    "/api/dashboard/overview",
    "/api/equipment",
    "/api/warnings",
]


def _load_smoke_test():
    """以文件路径加载 smoke_test.py，避免把 scripts/ 变成包。"""
    spec = importlib.util.spec_from_file_location("_nom_smoke_test", SMOKE_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


smoke = _load_smoke_test()


def summarize(body: object, limit: int = 200) -> str:
    """把 API 响应体压缩成单行摘要，避免刷屏。"""
    text = json.dumps(body, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def run_demo(
    base_url: str,
    nom_exe: Path,
    data_dir: Path,
    *,
    username: str,
    password: str,
    timeout: float,
    auto_start: bool,
) -> bool:
    """执行演示流程，返回是否全部通过。"""
    print(f"=== NOM 一键演示: {base_url} ===\n")
    proc = None
    ok = True
    try:
        if not smoke.health_ready(base_url):
            if not auto_start:
                print("FAIL: 服务未就绪，且已指定 --no-auto-start")
                return False
            if not nom_exe.exists():
                print(f"FAIL: 服务未就绪，且产物不存在: {nom_exe}")
                return False
            port = urlparse(base_url).port or 8080
            proc = smoke.start_process(nom_exe, data_dir, port)

        if not smoke.wait_for_health(base_url, timeout):
            print(f"FAIL: {timeout:.0f}s 内 /api/health 未就绪")
            return False
        print("  PASS: /api/health 就绪")

        with httpx.Client(base_url=base_url, follow_redirects=True, timeout=10) as client:
            print("\n[1/3] 登录...")
            if not smoke.login(client, username, password):
                return False
            print(f"  PASS: {username}")

            print("\n[2/3] 逐页访问...")
            for path in smoke.PAGES:
                resp = client.get(path, follow_redirects=True)
                passed = resp.status_code in (200, 301, 302)
                print(f"  {'PASS' if passed else 'FAIL'}: {path} -> {resp.status_code}")
                if not passed:
                    ok = False

            print("\n[3/3] 演示数据摘要...")
            for path in DEMO_APIS:
                resp = client.get(path)
                if resp.status_code != 200:
                    print(f"  FAIL: {path} -> {resp.status_code}")
                    ok = False
                    continue
                try:
                    body = resp.json()
                except ValueError:
                    print(f"  FAIL: {path} 响应非 JSON")
                    ok = False
                    continue
                print(f"  {path}: {summarize(body)}")

        return ok
    finally:
        if proc is not None:
            print("\n  停止由脚本启动的服务...")
            smoke.stop_process(proc)


def main(argv: list[str] | None = None) -> int:
    """解析参数并执行演示。"""
    parser = argparse.ArgumentParser(description="NOM 一键演示自检")
    parser.add_argument("--artifact", default=None, help="产物目录（自动启动时需要）")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080", help="服务基地址")
    parser.add_argument("--platform", default="windows", help="平台标识")
    parser.add_argument("--data-dir", default="./demo-data", help="数据目录")
    parser.add_argument("--username", default=smoke.DEFAULT_USERNAME, help="演示账号")
    parser.add_argument("--password", default=smoke.DEFAULT_PASSWORD, help="演示口令")
    parser.add_argument("--timeout", type=float, default=30.0, help="等待就绪秒数")
    parser.add_argument(
        "--no-auto-start",
        dest="auto_start",
        action="store_false",
        help="服务未就绪时不自动启动产物",
    )
    args = parser.parse_args(argv)

    if args.artifact:
        nom_exe = Path(args.artifact) / ("nom.exe" if args.platform == "windows" else "nom")
    else:
        nom_exe = Path("nom")
    data_dir = Path(args.data_dir)

    ok = run_demo(
        args.base_url,
        nom_exe,
        data_dir,
        username=args.username,
        password=args.password,
        timeout=args.timeout,
        auto_start=args.auto_start,
    )

    print(f"\n{'=' * 40}")
    if ok:
        print("演示 PASSED")
        return 0
    print("演示 FAILED")
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
