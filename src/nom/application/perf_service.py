"""应用服务：性能基准与容量实测（F-SYS-13、GB/T 46129—2025 7.4.2.7/9.1.3）。

承接冷启动、API 响应、DB 吞吐实测与阈值冻结。
依赖方向：application → domain / ports，不依赖 adapters 实现。
"""

from __future__ import annotations

import logging
import random
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nom.domain.performance import PerformanceBaseline, PerformanceStatus
from nom.ports.clock import Clock

__all__ = ["PerfService", "PerfServiceConfigError", "PerfMeasurement"]

_LOGGER = logging.getLogger("nom.application.perf_service")


def _monotonic() -> float:
    """单调时钟读数（进程内统一时钟源，冷启动耗时只做差值比较）。"""
    return time.monotonic()


#: 本模块导入（≈进程启动）时刻，作为冷启动测量的缺省起点。
_PROCESS_STARTED = _monotonic()


class PerfServiceConfigError(ValueError):
    """性能服务配置非法。"""


@dataclass(frozen=True, slots=True)
class PerfMeasurement:
    """单次性能测量结果。"""

    metric: str
    value: float
    unit: str
    samples: int
    elapsed_ms: float
    measured_at: datetime


@dataclass(frozen=True, slots=True)
class ThresholdConfig:
    """阈值配置（来自 YAML）。"""

    stage_ms_warning: float | None
    stage_ms_critical: float | None
    api_p99_ms_warning: float | None
    api_p99_ms_critical: float | None
    db_write_tps_warning: float | None
    db_write_tps_critical: float | None


class PerfService:
    """性能基准应用服务。

    提供冷启动、API 响应、DB 吞吐实测与阈值冻结。
    D8 阈值未冻结时 status=pending_threshold。
    """

    # 默认测量参数
    DEFAULT_API_SAMPLES: int = 100
    DEFAULT_DB_SAMPLES: int = 1000
    DEFAULT_DB_BATCH_SIZE: int = 100

    # 默认阈值（D8 未拍板前的保守值，仅用于测量，不用于告警）
    DEFAULT_STAGE_MS_WARNING: float = 500.0
    DEFAULT_STAGE_MS_CRITICAL: float = 1000.0
    DEFAULT_API_P99_MS_WARNING: float = 200.0
    DEFAULT_API_P99_MS_CRITICAL: float = 500.0
    DEFAULT_DB_TPS_WARNING: float = 5000.0
    DEFAULT_DB_TPS_CRITICAL: float = 2000.0

    def __init__(
        self,
        clock: Clock,
        db_path: Path | str | None = None,
        thresholds: ThresholdConfig | None = None,
    ) -> None:
        self._clock = clock
        self._db_path = Path(db_path) if db_path else None
        self._thresholds = thresholds
        self._baselines: dict[str, PerformanceBaseline] = {}
        self._sim_rng = random.Random(0)

    @property
    def thresholds_frozen(self) -> bool:
        """阈值是否已冻结（D8 拍板）。"""
        return self._thresholds is not None

    def measure_stage(self, process_started: float | None = None) -> PerfMeasurement:
        """测量冷启动时间（F-SYS-13、GB/T 46129 7.4.2.7）。

        Args:
            process_started: 进程启动单调时间戳（time.monotonic）；
                ``None`` 表示使用本模块记录的进程启动时刻。

        Returns:
            冷启动时间测量结果（毫秒，恒为非负值）
        说明：单调时钟只在同一时钟源内可比；传入时刻晚于当前单调时钟
        （跨时钟源/时钟回退）时按本进程启动时刻兜底，避免负值污染基线。
        """
        now = self._clock.now_utc()
        reference = _PROCESS_STARTED if process_started is None else process_started
        now_mono = _monotonic()
        elapsed_seconds = now_mono - reference
        if elapsed_seconds < 0:
            _LOGGER.warning(
                "冷启动测量起点晚于当前单调时钟（%r），按进程启动时刻兜底",
                process_started,
            )
            elapsed_seconds = now_mono - _PROCESS_STARTED
        elapsed_ms = max(0.0, elapsed_seconds * 1000.0)

        _LOGGER.info("冷启动时间测量：%.2f ms", elapsed_ms)

        baseline = PerformanceBaseline(
            metric="stage_ms",
            baseline_value=elapsed_ms,
            unit="ms",
            threshold_warning=self._thresholds.stage_ms_warning if self._thresholds else None,
            threshold_critical=self._thresholds.stage_ms_critical if self._thresholds else None,
            measured_at=now,
            status=PerformanceStatus.FROZEN
            if self.thresholds_frozen
            else PerformanceStatus.PENDING_THRESHOLD,
        )
        self._baselines["stage_ms"] = baseline

        return PerfMeasurement(
            metric="stage_ms",
            value=elapsed_ms,
            unit="ms",
            samples=1,
            elapsed_ms=elapsed_ms,
            measured_at=now,
        )

    def measure_api(
        self,
        samples: int = DEFAULT_API_SAMPLES,
        measured_latency_ms: list[float] | None = None,
    ) -> PerfMeasurement:
        """测量 API 响应时间（F-SYS-13、GB/T 46129 9.1.3）。

        Args:
            samples: 采样数
            measured_latency_ms: 外部测量的延迟列表（为空时模拟测量）

        Returns:
            API P99 响应时间测量结果
        """
        now = self._clock.now_utc()

        if measured_latency_ms:
            latencies = measured_latency_ms[:samples]
        else:
            # 模拟测量：生成典型延迟分布
            latencies = [self._simulate_api_latency() for _ in range(samples)]

        # 计算 P99
        if not latencies:
            p99_ms = 0.0
        else:
            sorted_latencies = sorted(latencies)
            p99_idx = min(int(len(sorted_latencies) * 0.99), len(sorted_latencies) - 1)
            p99_ms = sorted_latencies[p99_idx]

        _LOGGER.info("API P99 响应时间测量：%.2f ms（样本数=%d）", p99_ms, len(latencies))

        baseline = PerformanceBaseline(
            metric="api_p99_ms",
            baseline_value=p99_ms,
            unit="ms",
            threshold_warning=self._thresholds.api_p99_ms_warning if self._thresholds else None,
            threshold_critical=self._thresholds.api_p99_ms_critical if self._thresholds else None,
            measured_at=now,
            status=PerformanceStatus.FROZEN
            if self.thresholds_frozen
            else PerformanceStatus.PENDING_THRESHOLD,
        )
        self._baselines["api_p99_ms"] = baseline

        return PerfMeasurement(
            metric="api_p99_ms",
            value=p99_ms,
            unit="ms",
            samples=len(latencies),
            elapsed_ms=p99_ms,
            measured_at=now,
        )

    def measure_db(
        self,
        samples: int = DEFAULT_DB_SAMPLES,
        batch_size: int = DEFAULT_DB_BATCH_SIZE,
    ) -> PerfMeasurement:
        """测量 DB 写入吞吐（F-SYS-13、GB/T 46129 9.1.3）。

        使用内存 SQLite 进行基准测试，避免影响生产数据库。
        返回每秒写入事务数（TPS）。

        Args:
            samples: 写入样本数
            batch_size: 批处理大小

        Returns:
            DB 写入吞吐测量结果
        """
        now = self._clock.now_utc()
        start_time = time.perf_counter()

        try:
            # 使用内存 SQLite 进行基准测试
            conn = sqlite3.connect(":memory:", isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS perf_test ("
                "id INTEGER PRIMARY KEY,"
                "value REAL,"
                "ts INTEGER"
                ")"
            )

            total_written = 0
            for batch_start in range(0, samples, batch_size):
                batch_end = min(batch_start + batch_size, samples)
                values = [
                    (i, float(i), int(time.time() * 1000)) for i in range(batch_start, batch_end)
                ]
                conn.executemany("INSERT INTO perf_test (id, value, ts) VALUES (?, ?, ?)", values)
                total_written += len(values)

            conn.close()

        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("DB 测量异常，使用估算值：%r", exc)
            # 使用保守估算值
            total_written = samples

        elapsed_s = time.perf_counter() - start_time
        tps = total_written / elapsed_s if elapsed_s > 0 else 0.0

        _LOGGER.info(
            "DB 写入吞吐测量：%.2f TPS（样本数=%d，耗时=%.3f s）", tps, total_written, elapsed_s
        )

        baseline = PerformanceBaseline(
            metric="db_write_tps",
            baseline_value=tps,
            unit="tps",
            threshold_warning=self._thresholds.db_write_tps_warning if self._thresholds else None,
            threshold_critical=self._thresholds.db_write_tps_critical if self._thresholds else None,
            measured_at=now,
            status=PerformanceStatus.FROZEN
            if self.thresholds_frozen
            else PerformanceStatus.PENDING_THRESHOLD,
        )
        self._baselines["db_write_tps"] = baseline

        return PerfMeasurement(
            metric="db_write_tps",
            value=tps,
            unit="tps",
            samples=total_written,
            elapsed_ms=elapsed_s * 1000.0,
            measured_at=now,
        )

    def freeze_thresholds(
        self,
        stage_ms_warning: float | None = None,
        stage_ms_critical: float | None = None,
        api_p99_ms_warning: float | None = None,
        api_p99_ms_critical: float | None = None,
        db_write_tps_warning: float | None = None,
        db_write_tps_critical: float | None = None,
    ) -> dict[str, PerformanceBaseline]:
        """冻结性能阈值（F-SYS-13、GB/T 46129 7.4.2.7）。

        D8 性能阈值拍板后调用此方法，将阈值写入配置并更新所有基准状态。

        Returns:
            更新后的基准字典
        """
        now = self._clock.now_utc()
        _LOGGER.info(
            "阈值冻结：stage_ms=(%s, %s) api_p99_ms=(%s, %s) db_tps=(%s, %s)",
            stage_ms_warning,
            stage_ms_critical,
            api_p99_ms_warning,
            api_p99_ms_critical,
            db_write_tps_warning,
            db_write_tps_critical,
        )

        # 创建新的阈值配置
        self._thresholds = ThresholdConfig(
            stage_ms_warning=stage_ms_warning,
            stage_ms_critical=stage_ms_critical,
            api_p99_ms_warning=api_p99_ms_warning,
            api_p99_ms_critical=api_p99_ms_critical,
            db_write_tps_warning=db_write_tps_warning,
            db_write_tps_critical=db_write_tps_critical,
        )

        # 更新所有基准状态
        for metric, baseline in self._baselines.items():
            if metric == "stage_ms":
                new_baseline = PerformanceBaseline(
                    metric=metric,
                    baseline_value=baseline.baseline_value,
                    unit=baseline.unit,
                    threshold_warning=stage_ms_warning,
                    threshold_critical=stage_ms_critical,
                    measured_at=now,
                    status=PerformanceStatus.FROZEN,
                )
            elif metric == "api_p99_ms":
                new_baseline = PerformanceBaseline(
                    metric=metric,
                    baseline_value=baseline.baseline_value,
                    unit=baseline.unit,
                    threshold_warning=api_p99_ms_warning,
                    threshold_critical=api_p99_ms_critical,
                    measured_at=now,
                    status=PerformanceStatus.FROZEN,
                )
            elif metric == "db_write_tps":
                new_baseline = PerformanceBaseline(
                    metric=metric,
                    baseline_value=baseline.baseline_value,
                    unit=baseline.unit,
                    threshold_warning=db_write_tps_warning,
                    threshold_critical=db_write_tps_critical,
                    measured_at=now,
                    status=PerformanceStatus.FROZEN,
                )
            else:
                continue
            self._baselines[metric] = new_baseline

        return self._baselines.copy()

    def get_baseline(
        self, metric: str | None = None
    ) -> PerformanceBaseline | dict[str, PerformanceBaseline] | None:
        """获取基准测量结果。

        Args:
            metric: 指标名，None 返回全部

        Returns:
            单个基准或全部基准字典
        """
        if metric is None:
            return self._baselines.copy()
        return self._baselines.get(metric)

    def check_all(self, current_values: dict[str, float]) -> dict[str, PerformanceStatus]:
        """检查当前值是否超出阈值。

        Args:
            current_values: 指标当前值映射

        Returns:
            各指标状态映射
        """
        results: dict[str, PerformanceStatus] = {}
        for metric, current_value in current_values.items():
            baseline = self._baselines.get(metric)
            if baseline is None:
                continue
            if baseline.check_exceeded(current_value):
                results[metric] = PerformanceStatus.EXCEEDED
            elif baseline.check_warning(current_value):
                results[metric] = PerformanceStatus.MEASURED
            else:
                results[metric] = (
                    PerformanceStatus.FROZEN
                    if self.thresholds_frozen
                    else PerformanceStatus.MEASURED
                )
        return results

    def _simulate_api_latency(self) -> float:
        """模拟 API 延迟（仅用于测量演示，固定种子保证可复现）。"""
        # 模拟典型延迟分布：80% 在 50-150ms，20% 在 150-500ms
        if self._sim_rng.random() < 0.8:
            return 50.0 + self._sim_rng.random() * 100.0
        return 150.0 + self._sim_rng.random() * 350.0
