"""指标登记与 Prometheus 渲染的单元测试（C-OBS-03）。"""

from __future__ import annotations

import pytest

from nom.application.metrics import MetricsRegistry

pytestmark = pytest.mark.unit


def test_counter_renders_with_sorted_labels() -> None:
    registry = MetricsRegistry()
    registry.inc("nom_demo_total", labels={"b": "2", "a": "1"}, help_text="演示计数器")
    text = registry.render()
    assert "# TYPE nom_demo_total counter" in text
    assert 'nom_demo_total{a="1",b="2"} 1' in text


def test_summary_renders_sum_and_count() -> None:
    registry = MetricsRegistry()
    registry.observe("nom_demo_seconds", 0.25, help_text="耗时")
    registry.observe("nom_demo_seconds", 0.5, help_text="耗时")
    text = registry.render()
    assert "nom_demo_seconds_sum 0.75" in text
    assert "nom_demo_seconds_count 2" in text


def test_gauge_keeps_last_value() -> None:
    registry = MetricsRegistry()
    registry.set_gauge("nom_queue_depth", 3)
    registry.set_gauge("nom_queue_depth", 7, labels={"queue": "write"})
    text = registry.render()
    assert "nom_queue_depth 3" in text
    assert 'nom_queue_depth{queue="write"} 7' in text


def test_label_values_are_escaped() -> None:
    registry = MetricsRegistry()
    registry.inc("nom_demo_total", labels={"route": 'a"b\\c'})
    assert 'route="a\\"b\\\\c"' in registry.render()


def test_reset_clears_everything() -> None:
    registry = MetricsRegistry()
    registry.inc("nom_demo_total")
    registry.reset()
    assert registry.render() == ""
