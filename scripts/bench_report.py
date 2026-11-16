#!/usr/bin/env python
"""性能基准的数据模型、阈值常量与耗时统计工具（F-SYS-13）。

从 ``bench.py`` 拆出以满足单文件 ≤400 行红线；``bench.py`` 与 ``bench_cases.py``
均从此模块导入，避免循环依赖。
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx

__all__ = [
    "COLD_START_CONTAINER_MS",
    "COLD_START_LINUX_MS",
    "COLD_START_WIN_MS",
    "CONCURRENT_P95_MS",
    "CONCURRENT_USERS",
    "DASHBOARD_P95_MS",
    "DEFAULT_PASSWORD",
    "DEFAULT_USERNAME",
    "DIAGNOSIS_P95_MS",
    "TIMESERIES_P95_MS",
    "BenchmarkReport",
    "MetricResult",
    "TestStatus",
    "compute_percentiles",
    "measure_request",
    "save_report",
]

# ---------------------------------------------------------------------------
# 默认阈值（D8 决策，2026-11-09）
# ---------------------------------------------------------------------------

# 首页聚合接口 P95 ≤ 800 ms（2000 设备/20000 测点）
DASHBOARD_P95_MS = 800

# 单次诊断 P95 ≤ 1.5 s（单设备 7 测点、30 天）
DIAGNOSIS_P95_MS = 1500

# 时序查询 P95 ≤ 1 s（单设备 30 天 7 测点）
TIMESERIES_P95_MS = 1000

# 冷启动：Win ≤8s / Linux ≤5s / 容器 ≤10s
COLD_START_WIN_MS = 8000
COLD_START_LINUX_MS = 5000
COLD_START_CONTAINER_MS = 10000

# 2 并发 P95 ≤ 3s，无 database is locked
CONCURRENT_P95_MS = 3000
CONCURRENT_USERS = 30  # D8 决策

# 默认测试账号
DEFAULT_USERNAME = "admin"
DEFAULT_PASSWORD = "Nom@2026admin"


class TestStatus(StrEnum):
    """测试状态。"""

    PASS = "pass"
    FAIL = "fail"
    THRESHOLD_EXCEEDED = "threshold_exceeded"


@dataclass
class MetricResult:
    """单个指标测试结果。"""

    name: str
    target: float  # 目标阈值
    unit: str
    samples: int
    p50_ms: float
    p90_ms: float
    p95_ms: float
    p99_ms: float
    min_ms: float
    max_ms: float
    mean_ms: float
    std_ms: float
    status: str = TestStatus.PASS.value
    error: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class BenchmarkReport:
    """基准测试报告。"""

    version: str = "1.0.0"
    timestamp: str = ""
    base_url: str = ""
    platform: str = ""
    concurrency: int = 0
    thresholds: dict[str, float] = field(default_factory=dict)
    metrics: list[MetricResult] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    exit_code: int = 0

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat()


def measure_request(
    client: httpx.Client,
    method: str,
    path: str,
    **kwargs: Any,
) -> tuple[float, int, str | None]:
    """测量单个请求耗时。

    Returns:
        (耗时_ms, 状态码, 错误信息)
    """
    t0 = time.perf_counter()
    try:
        resp = client.request(method, path, **kwargs)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        return elapsed_ms, resp.status_code, None
    except httpx.RequestError as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000
        return elapsed_ms, 0, str(exc)


def compute_percentiles(values: list[float]) -> dict[str, float]:
    """计算百分位数。"""
    if not values:
        return {"p50": 0, "p90": 0, "p95": 0, "p99": 0, "min": 0, "max": 0, "mean": 0, "std": 0}
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    return {
        "p50": statistics.median(sorted_vals),
        "p90": sorted_vals[int(n * 0.90)] if n >= 10 else sorted_vals[-1],
        "p95": sorted_vals[int(n * 0.95)] if n >= 20 else sorted_vals[-1],
        "p99": sorted_vals[int(n * 0.99)] if n >= 100 else sorted_vals[-1],
        "min": sorted_vals[0],
        "max": sorted_vals[-1],
        "mean": statistics.mean(values),
        "std": statistics.stdev(values) if n > 1 else 0.0,
    }


def save_report(report: BenchmarkReport, output_path: Path) -> None:
    """保存 JSON 报告。"""
    data = {
        "version": report.version,
        "timestamp": report.timestamp,
        "base_url": report.base_url,
        "platform": report.platform,
        "concurrency": report.concurrency,
        "thresholds": report.thresholds,
        "metrics": [asdict(m) for m in report.metrics],
        "summary": report.summary,
    }
    output_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  报告已保存: {output_path}")
