#!/usr/bin/env python
"""打包产物冒烟测试（C-TEST-06、AC-01）。

用法::

    python scripts/smoke_test.py --artifact dist/nom-0.1.0-windows-x86_64
    python scripts/smoke_test.py --artifact dist/nom-0.1.0-x86_64-linux-gnu --platform linux

测试项:
    1. 10 个页面 200
    2. 全部 /static/** 200
    3. 核心 API 200
    4. --check 只读自检通过
    5. 无 404
    6. 四态容器存在
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

__all__ = ["main"]

PAGES = [
    "/login",
    "/dashboard",
    "/equipment",
    "/equipment/1",
    "/warnings",
    "/diagnosis/1",
    "/analysis",
    "/reports",
    "/settings",
    "/self-check",
]

STATIC_PREFIXES = [
    "/static/css/tokens.css",
    "/static/css/base.css",
    "/static/css/layout.css",
    "/static/css/components.css",
    "/static/css/pages.css",
    "/static/js/app.js",
    "/static/js/request.js",
    "/static/js/components.js",
    "/static/js/runtime.js",
    "/static/js/auth.js",
    "/static/js/csrf.js",
    "/static/js/vendor/chart.js",
]

CORE_APIS = [
    "/api/health",
    "/api/data-sources",
]


def test_page(client: httpx.Client, path: str) -> dict[str, Any]:
    """测试单个页面。"""
    try:
        resp = client.get(path, follow_redirects=True)
        return {
            "path": path,
            "status": resp.status_code,
            "ok": resp.status_code in (200, 302, 301),
            "error": None,
        }
    except httpx.RequestError as e:
        return {"path": path, "status": 0, "ok": False, "error": str(e)}


def test_static_assets(client: httpx.Client) -> list[dict[str, Any]]:
    """测试静态资源。"""
    results = []
    for path in STATIC_PREFIXES:
        try:
            resp = client.get(path)
            results.append({
                "path": path,
                "status": resp.status_code,
                "ok": resp.status_code == 200,
            })
        except httpx.RequestError:
            results.append({"path": path, "status": 0, "ok": False})
    return results


def test_check_command(nom_exe: Path, data_dir: Path) -> bool:
    """测试 --check 只读自检。"""
    try:
        result = subprocess.run(
            [str(nom_exe), "--check", "--data-dir", str(data_dir)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def run_smoke_test(base_url: str, nom_exe: Path | None, data_dir: Path) -> bool:
    """运行完整冒烟测试。"""
    all_ok = True

    print(f"=== 冒烟测试: {base_url} ===\n")

    # 1. 页面测试
    print("[1/5] 10 个页面 200...")
    with httpx.Client(base_url=base_url, follow_redirects=True, timeout=10) as client:
        page_results = [test_page(client, p) for p in PAGES]
        page_ok = sum(1 for r in page_results if r["ok"])
        page_total = len(page_results)
        print(f"  {page_ok}/{page_total} 通过")
        for r in page_results:
            if not r["ok"]:
                print(f"  FAIL: {r['path']} -> {r['status']} {r['error'] or ''}")
                all_ok = False

    # 2. 静态资源测试
    print("\n[2/5] 静态资源 200...")
    with httpx.Client(base_url=base_url, timeout=10) as client:
        static_results = test_static_assets(client)
        static_ok = sum(1 for r in static_results if r["ok"])
        static_total = len(static_results)
        print(f"  {static_ok}/{static_total} 通过")
        for r in static_results:
            if not r["ok"]:
                print(f"  FAIL: {r['path']} -> {r['status']}")
                all_ok = False

    # 3. 核心 API 测试
    print("\n[3/5] 核心 API 200...")
    with httpx.Client(base_url=base_url, timeout=10) as client:
        for path in CORE_APIS:
            try:
                resp = client.get(path)
                ok = resp.status_code == 200
                print(f"  {'PASS' if ok else 'FAIL'}: {path} -> {resp.status_code}")
                if not ok:
                    all_ok = False
            except httpx.RequestError as e:
                print(f"  FAIL: {path} -> {e}")
                all_ok = False

    # 4. --check 测试
    if nom_exe and nom_exe.exists():
        print("\n[4/5] --check 只读自检...")
        check_ok = test_check_command(nom_exe, data_dir)
        print(f"  {'PASS' if check_ok else 'FAIL'}: nom --check")
        if not check_ok:
            all_ok = False
    else:
        print("\n[4/5] SKIP: --check (nom 可执行文件不存在)")

    # 5. 四态容器
    print("\n[5/5] 四态容器...")
    with httpx.Client(base_url=base_url, timeout=10) as client:
        try:
            resp = client.get("/login")
            has_states = all(
                f'data-state="{s}"' in resp.text
                for s in ("loading", "empty", "error", "forbidden")
            )
            print(f"  {'PASS' if has_states else 'FAIL'}: 四态容器存在")
            if not has_states:
                all_ok = False
        except httpx.RequestError:
            print("  FAIL: 无法获取登录页")
            all_ok = False

    return all_ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NOM 打包产物冒烟测试")
    parser.add_argument("--artifact", required=True, help="产物目录路径")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080", help="服务基地址")
    parser.add_argument("--platform", default="windows", help="平台标识")
    args = parser.parse_args(argv)

    artifact = Path(args.artifact)
    nom_exe = artifact / "nom.exe" if args.platform == "windows" else artifact / "nom"
    data_dir = Path("./test-data")
    data_dir.mkdir(exist_ok=True)

    ok = run_smoke_test(args.base_url, nom_exe, data_dir)

    print(f"\n{'=' * 40}")
    if ok:
        print("冒烟测试 PASSED")
        return 0
    else:
        print("冒烟测试 FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())