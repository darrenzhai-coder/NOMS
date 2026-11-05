"""进程内轻量指标登记与 Prometheus 文本渲染（C-OBS-03）。

不使用任何外部 SDK：指标只存在于本进程内存中，``/metrics`` 按需渲染，
满足离线部署与「禁止外部遥测」要求（C-OBS-06）。
"""

from __future__ import annotations

import threading
from collections.abc import Mapping

__all__ = ["MetricsRegistry"]

Labels = tuple[tuple[str, str], ...]
_Meta = tuple[str, str]  # (类型, 帮助文本)


def _escape(value: str) -> str:
    """按 Prometheus 文本格式转义标签值。"""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _labels_text(labels: Labels) -> str:
    """把标签元组渲染成 ``{k="v"}``，无标签时返回空串。"""
    if not labels:
        return ""
    inner = ",".join(f'{key}="{_escape(value)}"' for key, value in labels)
    return "{" + inner + "}"


def _normalize(labels: Mapping[str, str] | None) -> Labels:
    """把标签映射转成排序后的元组，保证输出稳定。"""
    if not labels:
        return ()
    return tuple(sorted((str(key), str(value)) for key, value in labels.items()))


def _fmt(value: float) -> str:
    """格式化数值：整数不带小数点，其余保留足够精度。"""
    if float(value).is_integer():
        return str(int(value))
    return repr(round(float(value), 6))


class MetricsRegistry:
    """线程安全的计数器/摘要/仪表登记表。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._meta: dict[str, _Meta] = {}
        self._counters: dict[tuple[str, Labels], float] = {}
        self._summaries: dict[tuple[str, Labels], list[float]] = {}
        self._gauges: dict[tuple[str, Labels], float] = {}

    def _declare(self, name: str, kind: str, help_text: str) -> None:
        """登记指标元信息（同名的第一条生效）。"""
        self._meta.setdefault(name, (kind, help_text))

    def inc(
        self,
        name: str,
        *,
        labels: Mapping[str, str] | None = None,
        amount: float = 1.0,
        help_text: str = "",
    ) -> None:
        """计数器自增。"""
        key = (name, _normalize(labels))
        with self._lock:
            self._declare(name, "counter", help_text or name)
            self._counters[key] = self._counters.get(key, 0.0) + amount

    def observe(
        self,
        name: str,
        value: float,
        *,
        labels: Mapping[str, str] | None = None,
        help_text: str = "",
    ) -> None:
        """记录一次观测值，按 summary 的 ``_sum``/``_count`` 输出。"""
        key = (name, _normalize(labels))
        with self._lock:
            self._declare(name, "summary", help_text or name)
            slot = self._summaries.setdefault(key, [0.0, 0.0])
            slot[0] += float(value)
            slot[1] += 1.0

    def set_gauge(
        self,
        name: str,
        value: float,
        *,
        labels: Mapping[str, str] | None = None,
        help_text: str = "",
    ) -> None:
        """设置仪表当前值。"""
        key = (name, _normalize(labels))
        with self._lock:
            self._declare(name, "gauge", help_text or name)
            self._gauges[key] = float(value)

    def reset(self) -> None:
        """清空全部指标（仅用于测试）。"""
        with self._lock:
            self._meta.clear()
            self._counters.clear()
            self._summaries.clear()
            self._gauges.clear()

    def render(self) -> str:
        """渲染为 Prometheus 文本格式。"""
        with self._lock:
            meta = dict(self._meta)
            counters = dict(self._counters)
            summaries = {key: list(value) for key, value in self._summaries.items()}
            gauges = dict(self._gauges)

        lines: list[str] = []
        for name in sorted(meta):
            kind, help_text = meta[name]
            lines.append(f"# HELP {name} {help_text}")
            lines.append(f"# TYPE {name} {kind}")
            if kind == "counter":
                for (metric, labels), value in sorted(counters.items()):
                    if metric == name:
                        lines.append(f"{name}{_labels_text(labels)} {_fmt(value)}")
            elif kind == "gauge":
                for (metric, labels), value in sorted(gauges.items()):
                    if metric == name:
                        lines.append(f"{name}{_labels_text(labels)} {_fmt(value)}")
            else:
                for (metric, labels), summary in sorted(summaries.items()):
                    if metric == name:
                        lines.append(f"{name}_sum{_labels_text(labels)} {_fmt(summary[0])}")
                        lines.append(f"{name}_count{_labels_text(labels)} {_fmt(summary[1])}")
        return "\n".join(lines) + ("\n" if lines else "")
