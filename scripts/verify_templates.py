"""纯同步验证模板渲染（不经过 ASGI/asyncio，绕过沙箱网络限制）。

用法：
    .venv/Scripts/python.exe scripts/verify_templates.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jinja2 import Environment, FileSystemLoader, select_autoescape  # noqa: E402

from nom.application.config import Settings  # noqa: E402


def main() -> int:
    settings = Settings()
    templates_dir = ROOT / "templates"

    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )

    # 公共上下文（与 pages.py _ctx 一致）
    base_ctx: dict[str, object] = {
        "app_name": settings.app.name,
        "app_version": settings.app.version,
        "version": settings.app.version,
        "csrf_token": "",
        "client_tz": "Asia/Shanghai",
        "current_user": {
            "is_authenticated": False,
            "name": "",
            "role": "",
            "avatar": None,
            "email": "",
        },
        "current_route": "",
        "pages": [
            {"route": "/dashboard", "icon": "📊", "name": "首页态势", "requires_auth": True},
            {"route": "/equipment", "icon": "⚙️", "name": "设备台账", "requires_auth": True},
            {"route": "/warnings", "icon": "⚠️", "name": "预警待办", "requires_auth": True},
            {"route": "/analysis", "icon": "📈", "name": "分析节能", "requires_auth": True},
            {"route": "/reports", "icon": "📄", "name": "报告", "requires_auth": True},
            {"route": "/settings", "icon": "🔧", "name": "设置", "requires_auth": True},
            {"route": "/self-check", "icon": "✅", "name": "自检", "requires_auth": True},
        ],
    }

    templates = [
        ("login.html", {}),
        ("dashboard.html", {}),
        ("equipment.html", {}),
        ("equipment_detail.html", {"equipment_id": "TEST-001"}),
        ("warnings.html", {}),
        ("diagnosis_detail.html", {"diagnosis_id": "DX-001"}),
        ("analysis.html", {}),
        ("reports.html", {}),
        ("settings.html", {}),
        ("self_check.html", {}),
    ]

    failures = 0
    for name, extra in templates:
        ctx = {**base_ctx, **extra}
        try:
            rendered = env.get_template(name).render(**ctx)
            has_html = "<html" in rendered.lower()[:500]
            has_doctype = "<!doctype" in rendered.lower()[:100]
            if has_html and has_doctype:
                size = len(rendered)
                print(f"  OK   {name:30s}  {size:>6} bytes  <!DOCTYPE html> ✓")
            else:
                failures += 1
                print(f"  FAIL {name:30s}  渲染成功但缺少 <!DOCTYPE html> 或 <html> 标签")
        except Exception as exc:
            failures += 1
            print(f"  FAIL {name:30s}  {type(exc).__name__}: {exc}")

    print()
    if failures == 0:
        print("ALL PASS — 全部 10 个模板渲染正常")
        return 0
    print(f"FAILED — {failures} 个模板异常")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
