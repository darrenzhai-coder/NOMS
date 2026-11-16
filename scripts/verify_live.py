"""对已运行的服务做端到端校验（真实 HTTP + 会话 Cookie）。

用法：
    .venv/Scripts/python.exe scripts/verify_live.py [base_url]

默认 base_url = http://127.0.0.1:8080，账号取环境变量
``NOM_USER`` / ``NOM_PASSWORD``（默认 admin / Nom@2026admin）。

仅做只读校验，不触发任何写操作。
"""

from __future__ import annotations

import http.cookiejar
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"
USER = "admin"
PASSWORD = "Nom@2026admin"

# 页面 → 该页应调用的业务端点（验证模板已适配后端契约）
PAGES = {
    "/dashboard": "/api/dashboard/overview",
    "/equipment": "/api/equipment",
    "/equipment/RCP-001": "/api/equipment/",
    "/warnings": "/api/warnings",
    "/analysis": "/api/analysis/summary",
    "/reports": "/api/reports",
    "/settings": "/api/auth/password",
    "/self-check": "/api/self-check",
    "/diagnosis/DX-001": "/api/diagnosis/",
}


def main() -> int:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    payload = json.dumps({"username": USER, "password": PASSWORD}).encode("utf-8")
    request = urllib.request.Request(
        BASE + "/api/auth/login",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener.open(request, timeout=10) as response:
            body = json.load(response)
    except urllib.error.HTTPError as exc:
        print(f"FAIL 登录 HTTP {exc.code}: {exc.read()[:200]!r}")
        return 1

    print(f"登录：code={body.get('code')} message={body.get('message')}")
    if body.get("code") != 200:
        print("FAIL 登录失败，无法继续端到端校验")
        return 1

    cookies = {cookie.name: cookie.value for cookie in jar}
    print(f"会话 Cookie：{sorted(cookies)}（csrf={'csrf_token' in cookies}）")
    if "csrf_token" not in cookies:
        print("WARN 未下发 csrf_token，后续写操作会被拒绝")

    failures = 0
    print()
    print("== 页面（登录态） ==")
    for path, expected_api in PAGES.items():
        try:
            with opener.open(BASE + path, timeout=10) as response:
                html = response.read().decode("utf-8")
                status = response.status
        except urllib.error.HTTPError as exc:
            failures += 1
            print(f"  FAIL  {path:24s} HTTP {exc.code}")
            continue

        nav_count = html.count('class="nav-link')
        has_api = expected_api in html
        ok = status == 200 and nav_count >= 7 and has_api
        if not ok:
            failures += 1
        print(
            f"  {'OK  ' if ok else 'FAIL'}  {path:24s} status={status} "
            f"导航项={nav_count} 端点引用={has_api}"
        )

    print()
    print("== 关键 API（登录态） ==")
    for path in [
        "/api/analysis/summary",
        "/api/self-check",
        "/api/reports/RPT-2026-001",
    ]:
        try:
            with opener.open(BASE + path, timeout=10) as response:
                body = json.load(response)
            ok = body.get("code") == 200 and body.get("data") is not None
            if not ok:
                failures += 1
            print(f"  {'OK  ' if ok else 'FAIL'}  {path:34s} code={body.get('code')}")
        except urllib.error.HTTPError as exc:
            failures += 1
            print(f"  FAIL  {path:34s} HTTP {exc.code}")

    print()
    if failures == 0:
        print("ALL PASS - 登录态页面与 API 均正常")
        return 0
    print(f"FAILED - {failures} 项异常")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
