#!/usr/bin/env python
"""性能基准的 HTTP 场景用例（F-SYS-13）。

从 ``bench.py`` 拆出以满足单文件 ≤400 行红线。
"""

from __future__ import annotations

import httpx
from bench_report import (
    DASHBOARD_P95_MS,
    DIAGNOSIS_P95_MS,
    TIMESERIES_P95_MS,
    MetricResult,
    TestStatus,
    compute_percentiles,
    measure_request,
)

__all__ = ["test_dashboard_overview", "test_diagnosis", "test_timeseries_query"]


def test_dashboard_overview(
    client: httpx.Client,
    samples: int = 100,
    threshold_ms: float = DASHBOARD_P95_MS,
) -> MetricResult:
    """首页聚合接口测试。"""
    name = "首页聚合"
    latencies: list[float] = []
    errors: list[str] = []

    for _ in range(samples):
        elapsed, status, err = measure_request(client, "GET", "/api/dashboard/overview")
        latencies.append(elapsed)
        if err or status != 200:
            errors.append(err or f"status={status}")

    stats = compute_percentiles(latencies)
    status = TestStatus.PASS.value
    if stats["p95"] > threshold_ms:
        status = TestStatus.THRESHOLD_EXCEEDED.value
    elif errors:
        status = TestStatus.FAIL.value

    return MetricResult(
        name=name,
        target=threshold_ms,
        unit="ms",
        samples=samples,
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
        details={"error_count": len(errors)},
    )


def test_diagnosis(
    client: httpx.Client,
    samples: int = 50,
    threshold_ms: float = DIAGNOSIS_P95_MS,
) -> MetricResult:
    """单次诊断测试。"""
    name = "单次诊断"
    latencies: list[float] = []
    errors: list[str] = []

    # 使用演示设备 ID
    equipment_id = "dev-pump-001"

    for i in range(samples):
        elapsed, status, err = measure_request(
            client,
            "GET",
            f"/api/diagnosis/{i % 5 + 1}",
        )
        latencies.append(elapsed)
        if err or status != 200:
            errors.append(err or f"status={status}")

    stats = compute_percentiles(latencies)
    status = TestStatus.PASS.value
    if stats["p95"] > threshold_ms:
        status = TestStatus.THRESHOLD_EXCEEDED.value
    elif errors:
        status = TestStatus.FAIL.value

    return MetricResult(
        name=name,
        target=threshold_ms,
        unit="ms",
        samples=samples,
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
        details={"equipment_id": equipment_id, "error_count": len(errors)},
    )


def test_timeseries_query(
    client: httpx.Client,
    samples: int = 100,
    threshold_ms: float = TIMESERIES_P95_MS,
) -> MetricResult:
    """时序查询测试。"""
    name = "时序查询"
    latencies: list[float] = []
    errors: list[str] = []

    # 演示数据中的健康趋势接口作为时序查询代表
    for _ in range(samples):
        elapsed, status, err = measure_request(client, "GET", "/api/health/trend")
        latencies.append(elapsed)
        if err or status != 200:
            errors.append(err or f"status={status}")

    stats = compute_percentiles(latencies)
    status = TestStatus.PASS.value
    if stats["p95"] > threshold_ms:
        status = TestStatus.THRESHOLD_EXCEEDED.value
    elif errors:
        status = TestStatus.FAIL.value

    return MetricResult(
        name=name,
        target=threshold_ms,
        unit="ms",
        samples=samples,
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
        details={"error_count": len(errors)},
    )
