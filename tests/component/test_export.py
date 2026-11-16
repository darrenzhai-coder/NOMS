"""G16 报告历史查询、导出、水印、审计与打印样式组件测试。

判据：导出文件可解析；打印样式无 JS 可读；导出留痕；越权 403。
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.component.support import PASSWORD, AppEnv

from nom.adapters.clock_system import SystemClock
from nom.application.audit_service import AuditService

pytestmark = pytest.mark.component

_REPORT_DIR = Path(__file__).resolve().parents[2]
_PRINT_CSS = _REPORT_DIR / "static" / "css" / "print.css"


def _login(env: AppEnv, username: str) -> TestClient:
    """登录并返回携带会话 Cookie 的客户端。"""
    client = TestClient(env.app)
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return client


def _wire_export_services(env: AppEnv) -> None:
    """把审计与时钟挂到 app.state，模拟生产装配（不改受限 app.py）。"""
    assert env.audit_repository is not None
    env.app.state.audit = AuditService(writer=env.audit_repository, clock=SystemClock())
    env.app.state.clock = SystemClock()


def _parse_csv(payload: bytes) -> tuple[list[str], list[list[str]]]:
    """按 UTF-8 with BOM 解析 CSV。"""
    text = payload.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows, "CSV 至少应有表头"
    return rows[0], rows[1:]


def _export_entries(env: AppEnv) -> list[object]:
    """返回导出审计记录。"""
    assert env.audit_repository is not None
    return [e for e in env.audit_repository.list_entries() if e.action == "export"]


# ---------------------------------------------------------------------------
# 历史查询
# ---------------------------------------------------------------------------


def test_history_query_filters_by_equipment_and_time(audit_env: AppEnv) -> None:
    client = _login(audit_env, "viewer")

    filtered = client.get("/api/reports", params={"equipment_id": "SG-001"})
    assert filtered.status_code == 200
    items = filtered.json()["data"]["items"]
    assert [item["id"] for item in items] == ["RPT-2026-001"]
    assert items[0]["equipmentId"] == "SG-001"

    ranged = client.get(
        "/api/reports",
        params={"start": "2026-11-01", "end": "2026-11-06"},
    )
    assert ranged.status_code == 200
    assert ranged.json()["data"]["total"] >= 1

    invalid = client.get("/api/reports", params={"start": "not-a-date"})
    assert invalid.status_code == 200
    assert invalid.json()["code"] == 400


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------


def test_csv_is_parseable_and_carries_watermark(audit_env: AppEnv, tmp_path: Path) -> None:
    _wire_export_services(audit_env)
    client = _login(audit_env, "viewer")
    response = client.post("/api/reports/export", json={"format": "csv"})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert response.content.startswith("\ufeff".encode())

    path = tmp_path / "reports.csv"
    path.write_bytes(response.content)
    header, rows = _parse_csv(path.read_bytes())

    assert header[:8] == [
        "报告编号",
        "报告标题",
        "报告类型",
        "设备编号",
        "统计期间",
        "生成时间",
        "生成人",
        "状态",
    ]
    assert header[8:] == ["导出人", "导出时间", "请求编号", "数据范围"]
    assert len(rows) >= 1
    assert all(len(row) == len(header) for row in rows)
    assert rows[0][8] == "viewer"
    assert rows[0][9].strip(), "导出时间不得为空"
    assert "reports=" in rows[0][11]


def test_csv_export_records_audit(audit_env: AppEnv) -> None:
    _wire_export_services(audit_env)
    client = _login(audit_env, "viewer")
    assert client.post("/api/reports/export", json={"format": "csv"}).status_code == 200

    entries = _export_entries(audit_env)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.result == "success"
    assert entry.actor == "viewer"
    assert entry.target_type == "report_export"
    assert '"format": "csv"' in entry.detail_json
    assert '"sha256"' in entry.detail_json
    assert audit_env.audit_repository.verify_chain() is True  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# Word（标准库 OOXML）
# ---------------------------------------------------------------------------


def test_docx_is_parseable_and_carries_watermark(audit_env: AppEnv, tmp_path: Path) -> None:
    _wire_export_services(audit_env)
    client = _login(audit_env, "viewer")
    response = client.post("/api/reports/RPT-2026-001/export", params={"format": "docx"})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument"
    )

    path = tmp_path / "report.docx"
    path.write_bytes(response.content)
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        assert "[Content_Types].xml" in names
        assert "word/document.xml" in names
        document = archive.read("word/document.xml").decode("utf-8")

    assert "RPT-2026-001" in document
    assert "导出水印" in document
    assert "导出人" in document
    assert "请求编号" in document
    assert "数据范围" in document
    assert _export_entries(audit_env)[0].target_id == "RPT-2026-001"


# ---------------------------------------------------------------------------
# PDF 未落地
# ---------------------------------------------------------------------------


def test_pdf_export_is_not_faked(audit_env: AppEnv) -> None:
    _wire_export_services(audit_env)
    client = _login(audit_env, "viewer")
    response = client.post("/api/reports/RPT-2026-001/export", params={"format": "pdf"})
    assert response.status_code == 400
    assert "PDF" in response.json()["message"]
    assert not response.content.startswith(b"%PDF")


# ---------------------------------------------------------------------------
# 打印
# ---------------------------------------------------------------------------


def test_print_html_has_no_javascript_and_shows_watermark(audit_env: AppEnv) -> None:
    _wire_export_services(audit_env)
    client = _login(audit_env, "viewer")
    response = client.get("/api/reports/print/view", params={"ids": "RPT-2026-001"})
    assert response.status_code == 200
    body = response.text
    assert "<script" not in body.lower()
    assert "/static/css/print.css" in body
    assert "RPT-2026-001" in body
    assert "导出人：viewer" in body
    assert "请求编号" in body and "数据范围" in body


def test_print_css_hides_navigation_and_controls() -> None:
    css = _PRINT_CSS.read_text(encoding="utf-8")
    assert "@media print" in css
    assert "display: none" in css
    assert "@page" in css
    for selector in ("nav", ".sidebar", ".page-actions", ".chart-controls", "button", ".btn"):
        assert selector in css, f"打印样式必须隐藏 {selector}"
    assert ".print-watermark" in css


# ---------------------------------------------------------------------------
# 越权
# ---------------------------------------------------------------------------


def test_unknown_role_export_is_forbidden(audit_env: AppEnv) -> None:
    _wire_export_services(audit_env)
    client = _login(audit_env, "auditor")
    response = client.post("/api/reports/export", json={"format": "csv"})
    assert response.status_code == 403
    assert response.json()["code"] == 403
    assert _export_entries(audit_env) == []


def test_viewer_can_export_readonly_report(audit_env: AppEnv) -> None:
    _wire_export_services(audit_env)
    client = _login(audit_env, "viewer")
    response = client.post("/api/reports/export", json={"format": "csv"})
    assert response.status_code == 200
