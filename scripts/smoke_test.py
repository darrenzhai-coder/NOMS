#!/usr/bin/env python
"""打包产物冒烟测试（C-TEST-06、AC-01）。

用法::

    # 服务已手动启动
    python scripts/smoke_test.py --artifact dist/nom-0.1.0-windows-x86_64 \
        --base-url http://127.0.0.1:8080

    # 由脚本自动启动产物、测试、退出（默认行为）
    python scripts/smoke_test.py --artifact dist/nom-0.1.0-x86_64-linux-gnu --platform linux

测试项:
    1. /api/health 就绪（必要时自动启动产物）
    2. 登录态建立（预置测试账号）
    3. 10 个页面 200
    4. 全部 /static/** 200
    5. 核心 API 200（真实存在的接口）
    6. --check 只读自检通过
    7. 四态容器存在
"""

from __future__ import annotations

import argparse
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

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

# 只列真实存在的接口；禁止断言不存在的路径（T-24）
CORE_APIS = [
    "/api/health",
    "/api/dashboard/overview",
    "/api/equipment",
    "/api/warnings",
]

# bootstrap.py 预置的测试账号（is_first_login=0），仅用于冒烟环境
DEFAULT_USERNAME = "admin"
DEFAULT_PASSWORD = "Nom@2026admin"


def health_ready(base_url: str) -> bool:
    """服务是否已就绪。"""
    try:
        resp = httpx.get(f"{base_url}/api/health", timeout=3)
        return resp.status_code == 200
    except httpx.RequestError:
        return False


def wait_for_health(base_url: str, timeout: float) -> bool:
    """轮询等待服务就绪。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if health_ready(base_url):
            return True
        time.sleep(1)
    return False


def start_process(nom_exe: Path, data_dir: Path, port: int) -> subprocess.Popen[str]:
    """启动产物进程（只监听回环地址，不打开浏览器）。

    输出重定向到 ``<data_dir>/smoke-server.log`` 而非 ``PIPE``：
    Windows 管道缓冲区写满后子进程会阻塞在日志写入上，导致 /api/health
    永远不就绪（2026-11-16 实测）。落盘同时也便于失败排查。
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(nom_exe),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--data-dir",
        str(data_dir),
        "--no-browser",
    ]
    print(f"  启动: {' '.join(cmd)}")
    log_file = (data_dir / "smoke-server.log").open("w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        cmd,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    proc._smoke_log = log_file  # type: ignore[attr-defined] - 由 stop_process 关闭
    return proc


def stop_process(proc: subprocess.Popen[str]) -> None:
    """停止由本脚本启动的进程，并释放日志句柄。"""
    log_file = getattr(proc, "_smoke_log", None)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    if log_file is not None:
        log_file.close()


def login(client: httpx.Client, username: str, password: str) -> bool:
    """登录并保留会话 Cookie。"""
    try:
        resp = client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
    except httpx.RequestError as exc:
        print(f"  FAIL: 登录请求异常 {exc}")
        return False
    if resp.status_code != 200:
        print(f"  FAIL: 登录 -> {resp.status_code} {resp.text[:200]}")
        return False
    try:
        body = resp.json()
    except ValueError:
        print("  FAIL: 登录响应不是 JSON")
        return False
    if body.get("code") != 200:
        print(f"  FAIL: 登录 -> {body.get('code')} {body.get('message')}")
        return False
    return True


FOUR_STATES = ("loading", "empty", "error", "forbidden")


def test_four_states(client: httpx.Client) -> bool:
    """业务页存在状态容器，且 CSS 定义了四种状态。"""
    try:
        page = client.get("/dashboard")
        css = client.get("/static/css/components.css")
    except httpx.RequestError:
        return False
    if page.status_code != 200 or "state-container" not in page.text:
        return False
    return all(f'data-state="{state}"' in css.text for state in FOUR_STATES)


def test_page(client: httpx.Client, path: str) -> dict[str, Any]:
    """测试单个页面。"""
    try:
        resp = client.get(path, follow_redirects=True)
        return {
            "path": path,
            "status": resp.status_code,
            "ok": resp.status_code in (200, 301, 302),
            "error": None,
        }
    except httpx.RequestError as exc:
        return {"path": path, "status": 0, "ok": False, "error": str(exc)}


def discover_static_paths(nom_exe: Path) -> list[str]:
    """优先从产物中枚举全部静态资源；无产物时回退到关键资源列表。"""
    artifact_root = nom_exe.parent
    for candidate in (artifact_root / "_internal" / "static", artifact_root / "static"):
        if candidate.is_dir():
            paths = [
                "/static/" + path.relative_to(candidate).as_posix()
                for path in sorted(candidate.rglob("*"))
                if path.is_file()
            ]
            if paths:
                return paths
    return STATIC_PREFIXES


def test_static_assets(client: httpx.Client, paths: list[str]) -> list[dict[str, Any]]:
    """测试静态资源。"""
    results = []
    for path in paths:
        try:
            resp = client.get(path)
            results.append(
                {
                    "path": path,
                    "status": resp.status_code,
                    "ok": resp.status_code == 200,
                }
            )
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
            check=False,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def run_smoke_test(
    base_url: str,
    nom_exe: Path,
    data_dir: Path,
    *,
    username: str,
    password: str,
    timeout: float,
    auto_start: bool,
) -> bool:
    """运行完整冒烟测试。"""
    all_ok = True
    proc: subprocess.Popen[str] | None = None
    static_paths = discover_static_paths(nom_exe)

    print(f"=== 冒烟测试: {base_url} ===\n")

    try:
        # 0. 服务就绪（必要时自动启动）
        if not health_ready(base_url):
            if not auto_start:
                print("FAIL: 服务未就绪，且已指定 --no-auto-start")
                return False
            if not nom_exe.exists():
                print(f"FAIL: 服务未就绪，且产物不存在: {nom_exe}")
                return False
            port = urlparse(base_url).port or 8080
            proc = start_process(nom_exe, data_dir, port)
        else:
            print("  服务已就绪，跳过启动")

        if not wait_for_health(base_url, timeout):
            print(f"FAIL: {timeout:.0f}s 内 /api/health 未就绪")
            return False
        print("  PASS: /api/health 就绪")

        # 1-5. 登录后测试四态、页面、静态资源、核心 API
        with httpx.Client(base_url=base_url, follow_redirects=True, timeout=10) as client:
            print("\n[1/6] 登录...")
            login_ok = login(client, username, password)
            print(f"  {'PASS' if login_ok else 'FAIL'}: {username}")
            if not login_ok:
                return False

            print("\n[2/6] 四态容器...")
            four_ok = test_four_states(client)
            print(f"  {'PASS' if four_ok else 'FAIL'}: 四态容器与 CSS 状态定义")
            if not four_ok:
                all_ok = False

            print("\n[3/6] 10 个页面 200...")
            page_results = [test_page(client, path) for path in PAGES]
            page_ok = sum(1 for result in page_results if result["ok"])
            print(f"  {page_ok}/{len(page_results)} 通过")
            for result in page_results:
                if not result["ok"]:
                    print(f"  FAIL: {result['path']} -> {result['status']} {result['error'] or ''}")
                    all_ok = False

            print("\n[4/6] 静态资源 200...")
            static_results = test_static_assets(client, static_paths)
            static_ok = sum(1 for result in static_results if result["ok"])
            print(f"  {static_ok}/{len(static_results)} 通过")
            for result in static_results:
                if not result["ok"]:
                    print(f"  FAIL: {result['path']} -> {result['status']}")
                    all_ok = False

            print("\n[5/6] 核心 API 200...")
            for path in CORE_APIS:
                try:
                    resp = client.get(path)
                    ok = resp.status_code == 200
                    print(f"  {'PASS' if ok else 'FAIL'}: {path} -> {resp.status_code}")
                    if not ok:
                        all_ok = False
                except httpx.RequestError as exc:
                    print(f"  FAIL: {path} -> {exc}")
                    all_ok = False

        # 6. --check
        if nom_exe.exists():
            print("\n[6/6] --check 只读自检...")
            check_ok = test_check_command(nom_exe, data_dir)
            print(f"  {'PASS' if check_ok else 'FAIL'}: nom --check")
            if not check_ok:
                all_ok = False
        else:
            print("\n[6/6] SKIP: --check（产物可执行文件不存在）")

        return all_ok
    finally:
        if proc is not None:
            print("\n  停止由脚本启动的服务...")
            stop_process(proc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NOM 打包产物冒烟测试")
    parser.add_argument("--artifact", required=True, help="产物目录路径")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080", help="服务基地址")
    parser.add_argument("--platform", default="windows", help="平台标识")
    parser.add_argument("--data-dir", default="./test-data", help="数据目录")
    parser.add_argument("--username", default=DEFAULT_USERNAME, help="测试账号")
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="测试口令")
    parser.add_argument("--timeout", type=float, default=30.0, help="等待服务就绪的秒数")
    parser.add_argument(
        "--no-auto-start",
        dest="auto_start",
        action="store_false",
        help="服务未就绪时不自动启动产物",
    )
    args = parser.parse_args(argv)

    artifact = Path(args.artifact)
    nom_exe = artifact / ("nom.exe" if args.platform == "windows" else "nom")
    data_dir = Path(args.data_dir)

    ok = run_smoke_test(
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
        print("冒烟测试 PASSED")
        return 0
    print("冒烟测试 FAILED")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
