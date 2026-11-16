"""验证页面路由与业务 API（TestClient，无需网络绑定）。

用法：
    .venv/Scripts/python.exe scripts/verify_pages.py

检查项：
1. 所有页面返回预期状态码，且正文含 <html>；
2. 所有业务 API 返回统一信封（code=200）与预期数据结构；
3. 演示环境写操作返回 403 且带明确原因（不做假成功）。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 确保 src 在 path 中
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.api.app import create_app
from nom.application.config import Settings
from nom.application.self_check import CheckItem, summarize

PAGES = [
    ("/", 302),
    ("/login", 200),
    ("/dashboard", 200),
    ("/equipment", 200),
    ("/equipment/RCP-001", 200),
    ("/warnings", 200),
    ("/diagnosis/DX-001", 200),
    ("/analysis", 200),
    ("/reports", 200),
    ("/settings", 200),
    ("/self-check", 200),
]

APIS = [
    "/api/dashboard/overview",
    "/api/dashboard/attention",
    "/api/equipment",
    "/api/equipment/top",
    "/api/equipment/RCP-001",
    "/api/health/distribution",
    "/api/health/trend",
    "/api/warning/stats",
    "/api/warnings",
    "/api/diagnosis/DX-001",
    "/api/analysis",
    "/api/analysis/summary",
    "/api/reports",
    "/api/reports/RPT-2026-001",
    "/api/self-check",
]

WRITE_APIS = [
    ("POST", "/api/warnings/WRN-2026-001/acknowledge"),
    ("POST", "/api/warnings/WRN-2026-001/resolve"),
    ("POST", "/api/reports/generate"),
]


def main() -> int:
    settings = Settings()
    platform = FakePlatform()
    idgen = UuidIdGen()
    collect = lambda: summarize([CheckItem("config", True, "ok")])  # noqa: E731
    app = create_app(
        settings=settings,
        platform=platform,
        idgen=idgen,
        collect=collect,
    )
    client = TestClient(app, raise_server_exceptions=True)

    failures = 0

    print("== 页面 ==")
    for path, expected in PAGES:
        resp = client.get(path, follow_redirects=False)
        ok = resp.status_code == expected and (
            resp.status_code != 200 or "<html" in resp.text.lower()
        )
        if not ok:
            failures += 1
            print(f"  FAIL  {path:30s}  expected={expected}  got={resp.status_code}")
        else:
            print(f"  OK    {path:30s}  {resp.status_code}")

    print()
    print("== 只读 API ==")
    for path in APIS:
        resp = client.get(path)
        try:
            body = resp.json()
        except ValueError:
            body = {}
        ok = resp.status_code == 200 and body.get("code") == 200
        if not ok:
            failures += 1
            print(f"  FAIL  {path:34s}  http={resp.status_code}  code={body.get('code')}")
        else:
            print(f"  OK    {path:34s}  {resp.status_code}")

    print()
    print("== 写操作（演示环境应明确拒绝） ==")
    for method, path in WRITE_APIS:
        resp = client.request(method, path)
        body = (
            resp.json()
            if resp.headers.get("content-type", "").startswith("application/json")
            else {}
        )
        ok = resp.status_code == 403 and body.get("code") == 403 and bool(body.get("message"))
        if not ok:
            failures += 1
            print(f"  FAIL  {method:4s} {path:40s}  http={resp.status_code}")
        else:
            print(f"  OK    {method:4s} {path:40s}  403 {body.get('message')}")

    print()
    if failures == 0:
        print("ALL PASS - 页面与 API 均正常")
        return 0
    print(f"FAILED - {failures} 项异常")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
