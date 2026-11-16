#!/usr/bin/env python
"""性能基准测试脚本（F-SYS-13、GB/T 46129—2025 9.1.3、NFR-PERF-01~05）。

用法::

    # 服务已手动启动
    python scripts/bench.py --base-url http://127.0.0.1:8080

    # 由脚本自动启动产物、测试、退出
    python scripts/bench.py --artifact dist/nom-0.2.0-x86_64-linux-gnu --platform linux

    # 输出 JSON 报告
    python scripts/bench.py --json-report report.json

    # 自定义并发用户数（D8 决策：30）
    python scripts/bench.py --concurrency 30

退出码：0 全部通过；1 任一项失败或超阈值。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

# 同目录辅助模块（拆出以满足单文件 ≤400 行红线）
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from bench_cases import test_dashboard_overview, test_diagnosis, test_timeseries_query  # noqa: E402
from bench_report import (  # noqa: E402
    COLD_START_CONTAINER_MS,
    COLD_START_LINUX_MS,
    COLD_START_WIN_MS,
    CONCURRENT_P95_MS,
    CONCURRENT_USERS,
    DASHBOARD_P95_MS,
    DEFAULT_PASSWORD,
    DEFAULT_USERNAME,
    DIAGNOSIS_P95_MS,
    TIMESERIES_P95_MS,
    BenchmarkReport,
    MetricResult,
    TestStatus,
    compute_percentiles,
    measure_request,
    save_report,
)

__all__ = ["main"]


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


def health_ready(base_url: str, timeout: float = 3.0) -> bool:
    """服务是否已就绪。"""
    try:
        resp = httpx.get(f"{base_url}/api/health", timeout=timeout)
        return resp.status_code == 200
    except httpx.RequestError:
        return False


def wait_for_health(base_url: str, timeout: float) -> bool:
    """轮询等待服务就绪。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if health_ready(base_url):
            return True
        time.sleep(0.5)
    return False


def start_process(nom_exe: Path, data_dir: Path, port: int) -> subprocess.Popen[str]:
    """启动产物进程（只监听回环地址，不打开浏览器）。"""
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
    return subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
    )


def stop_process(proc: subprocess.Popen[str]) -> None:
    """停止由本脚本启动的进程。"""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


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


def test_cold_start(
    nom_exe: Path,
    data_dir: Path,
    platform: str = "windows",
    threshold_win_ms: float = COLD_START_WIN_MS,
    threshold_linux_ms: float = COLD_START_LINUX_MS,
    threshold_container_ms: float = COLD_START_CONTAINER_MS,
) -> MetricResult:
    """冷启动测试。"""
    name = "冷启动"

    threshold_ms = (
        threshold_win_ms
        if platform == "windows"
        else threshold_linux_ms
        if platform == "linux"
        else threshold_container_ms
    )

    # 清理数据目录
    import shutil

    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True)

    port = 8081  # 避免与默认端口冲突
    t0 = time.perf_counter()
    proc = start_process(nom_exe, data_dir, port)

    # 等待服务就绪
    base_url = f"http://127.0.0.1:{port}"
    ready = wait_for_health(base_url, timeout=60)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    stop_process(proc)

    status = TestStatus.PASS.value
    error = None
    if not ready:
        status = TestStatus.FAIL.value
        error = "服务未在 60s 内就绪"
    elif elapsed_ms > threshold_ms:
        status = TestStatus.THRESHOLD_EXCEEDED.value

    return MetricResult(
        name=name,
        target=threshold_ms,
        unit="ms",
        samples=1,
        p50_ms=elapsed_ms,
        p90_ms=elapsed_ms,
        p95_ms=elapsed_ms,
        p99_ms=elapsed_ms,
        min_ms=elapsed_ms,
        max_ms=elapsed_ms,
        mean_ms=elapsed_ms,
        std_ms=0.0,
        status=status,
        error=error,
        details={"platform": platform, "ready": ready},
    )


def test_concurrent_users(
    client: httpx.Client,
    concurrency: int = CONCURRENT_USERS,
    samples: int = 100,
    threshold_ms: float = CONCURRENT_P95_MS,
) -> MetricResult:
    """并发用户测试。"""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    name = f"并发用户({concurrency})"
    latencies: list[float] = []
    errors: list[str] = []
    locked_errors = 0

    def _worker() -> None:
        """单个用户工作线程。"""
        nonlocal latencies, errors, locked_errors
        # 使用独立 session
        with httpx.Client(
            base_url=str(client.base_url),
            follow_redirects=True,
            timeout=30,
        ) as worker_client:
            # 登录
            if not login(worker_client, DEFAULT_USERNAME, DEFAULT_PASSWORD):
                errors.append("login_failed")
                return

            # 执行多次请求
            for _ in range(samples // concurrency):
                elapsed, status, err = measure_request(
                    worker_client,
                    "GET",
                    "/api/dashboard/overview",
                )
                latencies.append(elapsed)
                if err:
                    if "database is locked" in err.lower() or "database is locked" in str(status):
                        locked_errors += 1
                    errors.append(err)
                elif status != 200:
                    errors.append(f"status={status}")

    # 并发执行
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [executor.submit(_worker) for _ in range(concurrency)]
        for f in as_completed(futures):
            f.result()  # 等待完成

    stats = compute_percentiles(latencies)
    status = TestStatus.PASS.value
    if stats["p95"] > threshold_ms:
        status = TestStatus.THRESHOLD_EXCEEDED.value
    elif locked_errors > 0:
        status = TestStatus.FAIL.value
        errors.insert(0, f"database is locked x{locked_errors}")
    elif errors:
        status = TestStatus.FAIL.value

    return MetricResult(
        name=name,
        target=threshold_ms,
        unit="ms",
        samples=len(latencies),
        p50_ms=stats["p50"],
        p90_ms=stats["p90"],
        p95_ms=stats["p95"],
        p99_ms=stats["p99"],
        min_ms=stats["min"],
        max_ms=stats["max"],
        mean_ms=stats["mean"],
        std_ms=stats["std"],
        status=status,
        error=errors[0] if errors else None,
        details={
            "concurrency": concurrency,
            "error_count": len(errors),
            "locked_errors": locked_errors,
        },
    )


# ---------------------------------------------------------------------------
# 主测试运行器
# ---------------------------------------------------------------------------


def run_benchmarks(
    base_url: str,
    nom_exe: Path | None,
    data_dir: Path,
    platform: str,
    concurrency: int,
    username: str,
    password: str,
    timeout: float,
    auto_start: bool,
) -> BenchmarkReport:
    """运行完整基准测试。"""
    report = BenchmarkReport(
        base_url=base_url,
        platform=platform,
        concurrency=concurrency,
        thresholds={
            "dashboard_p95_ms": DASHBOARD_P95_MS,
            "diagnosis_p95_ms": DIAGNOSIS_P95_MS,
            "timeseries_p95_ms": TIMESERIES_P95_MS,
            "concurrent_p95_ms": CONCURRENT_P95_MS,
        },
    )

    proc: subprocess.Popen[str] | None = None

    try:
        # 0. 服务就绪
        print(f"\n=== 性能基准测试: {base_url} ===\n")

        if not health_ready(base_url):
            if not auto_start:
                print("FAIL: 服务未就绪，且已指定 --no-auto-start")
                report.exit_code = 1
                return report
            if nom_exe is None or not nom_exe.exists():
                print("FAIL: 服务未就绪，且产物不存在")
                report.exit_code = 1
                return report
            port = urlparse(base_url).port or 8080
            proc = start_process(nom_exe, data_dir, port)
        else:
            print("  服务已就绪，跳过启动")

        if not wait_for_health(base_url, timeout):
            print(f"FAIL: {timeout:.0f}s 内 /api/health 未就绪")
            report.exit_code = 1
            return report
        print("  PASS: /api/health 就绪")

        # 登录
        with httpx.Client(
            base_url=base_url,
            follow_redirects=True,
            timeout=30,
        ) as client:
            print("\n[登录]...")
            if not login(client, username, password):
                report.exit_code = 1
                return report
            print(f"  PASS: {username}")

            # 1. 首页聚合
            print("\n[1/5] 首页聚合接口 P95...")
            result = test_dashboard_overview(client)
            report.metrics.append(result)
            print(
                f"  {'PASS' if result.status == 'pass' else 'FAIL'}: P95={result.p95_ms:.1f}ms (目标≤{result.target}ms)"
            )

            # 2. 单次诊断
            print("\n[2/5] 单次诊断 P95...")
            result = test_diagnosis(client)
            report.metrics.append(result)
            print(
                f"  {'PASS' if result.status == 'pass' else 'FAIL'}: P95={result.p95_ms:.1f}ms (目标≤{result.target}ms)"
            )

            # 3. 时序查询
            print("\n[3/5] 时序查询 P95...")
            result = test_timeseries_query(client)
            report.metrics.append(result)
            print(
                f"  {'PASS' if result.status == 'pass' else 'FAIL'}: P95={result.p95_ms:.1f}ms (目标≤{result.target}ms)"
            )

            # 4. 并发测试
            print(f"\n[4/5] 并发用户({concurrency}) P95...")
            result = test_concurrent_users(client, concurrency=concurrency)
            report.metrics.append(result)
            print(
                f"  {'PASS' if result.status == 'pass' else 'FAIL'}: P95={result.p95_ms:.1f}ms (目标≤{result.target}ms)"
            )

        # 5. 冷启动（需要产物）
        if nom_exe and nom_exe.exists():
            print("\n[5/5] 冷启动时间...")
            result = test_cold_start(nom_exe, data_dir / "cold-start", platform)
            report.metrics.append(result)
            print(
                f"  {'PASS' if result.status == 'pass' else 'FAIL'}: {result.p95_ms:.1f}ms (目标≤{result.target}ms)"
            )
        else:
            print("\n[5/5] 冷启动: 跳过（产物不存在）")

        # 汇总
        passed = sum(1 for m in report.metrics if m.status == TestStatus.PASS.value)
        failed = sum(1 for m in report.metrics if m.status == TestStatus.FAIL.value)
        exceeded = sum(1 for m in report.metrics if m.status == TestStatus.THRESHOLD_EXCEEDED.value)

        report.summary = {
            "total": len(report.metrics),
            "passed": passed,
            "failed": failed,
            "threshold_exceeded": exceeded,
        }

        report.exit_code = 0 if failed == 0 and exceeded == 0 else 1

        print(f"\n{'=' * 50}")
        print(f"汇总: {passed} 通过 / {failed} 失败 / {exceeded} 超阈值")

        return report
    finally:
        if proc is not None:
            print("\n  停止由脚本启动的服务...")
            stop_process(proc)


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """解析参数并执行基准测试。"""
    parser = argparse.ArgumentParser(description="NOM 性能基准测试")
    parser.add_argument("--artifact", default=None, help="产物目录（自动启动时需要）")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080", help="服务基地址")
    parser.add_argument("--platform", default="windows", help="平台标识")
    parser.add_argument("--data-dir", default="./bench-data", help="数据目录")
    parser.add_argument("--username", default=DEFAULT_USERNAME, help="测试账号")
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="测试口令")
    parser.add_argument("--timeout", type=float, default=60.0, help="等待就绪秒数")
    parser.add_argument("--concurrency", type=int, default=CONCURRENT_USERS, help="并发用户数")
    parser.add_argument("--json-report", default=None, help="JSON 报告输出路径")
    parser.add_argument(
        "--no-auto-start",
        dest="auto_start",
        action="store_false",
        help="服务未就绪时不自动启动产物",
    )
    args = parser.parse_args(argv)

    nom_exe = None
    if args.artifact:
        nom_exe = Path(args.artifact) / ("nom.exe" if args.platform == "windows" else "nom")
    data_dir = Path(args.data_dir)

    report = run_benchmarks(
        base_url=args.base_url,
        nom_exe=nom_exe,
        data_dir=data_dir,
        platform=args.platform,
        concurrency=args.concurrency,
        username=args.username,
        password=args.password,
        timeout=args.timeout,
        auto_start=args.auto_start,
    )

    if args.json_report:
        save_report(report, Path(args.json_report))

    return report.exit_code


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
