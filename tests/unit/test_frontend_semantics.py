"""前端状态语义与对比度回归测试。

覆盖 UI 重构阶段 2A 的安全关键改动（C-FE-07 / C-FE-11 / C-TEST-08）：

* 故障结论保留后端三态 ``status``，仅以 ``variant`` 驱动视觉，避免统计与审计漏判；
* ``fault`` 与 ``risk`` 不得使用完全相同的色 + 形（R-01）；
* 未登记状态原位展示，并提供键盘/读屏可达的核查提示（R-04）；
* 语义前景/背景 token 对比度不低于 WCAG AA 4.5:1。

本文件只读取静态文本与 CSS，不启动服务、不访问数据库。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
CSS = ROOT / "static" / "css"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _token(name: str) -> str:
    text = _read(CSS / "tokens.css")
    match = re.search(rf"--{re.escape(name)}\s*:\s*(#[0-9a-fA-F]{{6}})", text)
    assert match is not None, f"token --{name} 未在 tokens.css 中定义"
    return match.group(1)


def _luminance(hex_color: str) -> float:
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(foreground: str, background: str) -> float:
    first, second = _luminance(foreground), _luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def test_fault_keeps_three_state_status_and_uses_separate_variant() -> None:
    """故障必须保留 confirmed 三态语义，视觉变体单独存放（R-02）。"""
    text = _read(TEMPLATES / "diagnosis_detail.html")

    assert re.search(r"fault:\s*\{\s*status:\s*'confirmed'", text), "fault 必须保留后端三态 status"
    assert re.search(r"fault:\s*\{[^}]*variant:\s*'fault'", text), "fault 必须有独立视觉 variant"
    assert "conclusion-status ${verdictMeta.variant}" in text
    assert 'data-status="${verdictMeta.status}"' in text


def test_fault_and_risk_shapes_are_distinct() -> None:
    """明确故障为实心菱形，健康风险为空心菱形，两者不得同形（R-01）。"""
    text = _read(CSS / "badges.css")

    fault = re.search(r"\.conclusion-status\.fault::before[^{]*\{(.*?)\}", text, re.S)
    risk = re.search(r"\.conclusion-status\.risk::before[^{]*\{(.*?)\}", text, re.S)

    assert fault is not None, "缺少 .conclusion-status.fault::before 形状规则"
    assert risk is not None, "缺少 .conclusion-status.risk::before 形状规则"
    assert "border: 0" in fault.group(1), "fault 应为实心菱形"
    assert "border: 0" not in risk.group(1), "risk 应为空心菱形，不得与 fault 同形"


def test_unknown_status_has_accessible_hint() -> None:
    """未登记状态必须保留文案并提供可访问核查提示（R-04）。"""
    for name in ("warnings.html", "equipment.html"):
        text = _read(TEMPLATES / name)
        assert "未登记状态" in text, f"{name} 缺少未登记状态文案"
        assert "请人工核查" in text, f"{name} 缺少人工核查提示"
        assert "aria-label=" in text, f"{name} 缺少读屏可达提示"
        assert "escapeAttr" in text, f"{name} 缺少原始值转义，存在注入风险"


def test_unknown_badge_shape_differs_from_retired() -> None:
    """未登记状态用虚线方框，与退役的实线方框区分。"""
    text = _read(CSS / "badges.css")
    assert re.search(
        r"\.status-badge\.status-unknown::before\s*\{[^}]*border-style:\s*dashed",
        text,
        re.S,
    )


def test_semantic_color_pairs_meet_wcag_aa() -> None:
    """语义前景/背景组合对比度不低于 4.5:1（C-FE-11）。"""
    pairs = [
        ("color-danger-fg", "color-danger-bg"),
        ("color-warning-fg", "color-warning-bg"),
        ("color-success-fg", "color-success-bg"),
        ("color-info-fg", "color-info-bg"),
        ("health-healthy-fg", "health-healthy-bg"),
        ("health-degraded-fg", "health-degraded-bg"),
        ("health-risk-fg", "health-risk-bg"),
        ("color-neutral-fg", "color-neutral-bg"),
        ("level-critical-fg", "level-critical-bg"),
        ("level-major-fg", "level-major-bg"),
        ("level-minor-fg", "level-minor-bg"),
        ("level-info-fg", "level-info-bg"),
    ]

    failures = []
    for fg_name, bg_name in pairs:
        ratio = _contrast(_token(fg_name), _token(bg_name))
        if ratio < 4.5:
            failures.append(f"{fg_name}/{bg_name} = {ratio:.2f}:1")

    assert not failures, "对比度不达标: " + ", ".join(failures)


def test_stylesheet_load_order() -> None:
    """样式必须按 tokens → base → layout → components → badges → pages 顺序加载。"""
    text = _read(TEMPLATES / "base.html")
    order = [
        "tokens.css",
        "base.css",
        "layout.css",
        "components.css",
        "badges.css",
        "pages.css",
    ]
    positions = [text.find(name) for name in order]

    assert all(position >= 0 for position in positions), "存在未引用的样式文件"
    assert positions == sorted(positions), "样式加载顺序错误，后加载的层会覆盖前层"