"""报告历史查询与导出（F-REP-01/02、GB/T 46129—2025 7.5.6）。

纯应用层逻辑：不依赖 FastAPI/SQLAlchemy，不直接读取系统时间。
导出文件统一携带审计水印（导出人、导出时间、request_id、数据范围）。
CSV 为 UTF-8 with BOM；Word 由标准库 ``zipfile`` 生成最小 OOXML，
不引入未锁定依赖；PDF 未落地，由打印友好 HTML 承担。
"""

from __future__ import annotations

import csv
import io
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time
from html import escape
from xml.sax.saxutils import escape as xml_escape

__all__ = [
    "CSV_COLUMNS",
    "ExportWatermark",
    "ReportRow",
    "build_scope",
    "query_reports",
    "render_print_html",
    "to_csv",
    "to_docx",
]

#: CSV 列顺序：与报告页面及导出水印保持一致。
CSV_COLUMNS: tuple[str, ...] = (
    "报告编号",
    "报告标题",
    "报告类型",
    "设备编号",
    "统计期间",
    "生成时间",
    "生成人",
    "状态",
    "导出人",
    "导出时间",
    "请求编号",
    "数据范围",
)

_WATERMARK_COLUMNS: tuple[str, ...] = ("导出人", "导出时间", "请求编号", "数据范围")


def _text(value: object) -> str:
    """把任意值归一为文本；``None`` 转为空串。"""
    return "" if value is None else str(value)


@dataclass(frozen=True, slots=True)
class ReportRow:
    """报告列表行（只读视图，字段与页面口径一致）。"""

    report_id: str
    title: str
    report_type: str
    equipment_id: str
    period: str
    created_at: str
    author: str
    status: str

    @classmethod
    def from_mapping(cls, raw: Mapping[str, object]) -> ReportRow:
        """由演示/仓储记录构造只读行，缺失字段留空而不报错。"""
        return cls(
            report_id=_text(raw.get("id")),
            title=_text(raw.get("title")),
            report_type=_text(raw.get("type")),
            equipment_id=_text(raw.get("equipmentId")),
            period=_text(raw.get("period")),
            created_at=_text(raw.get("createdAt")),
            author=_text(raw.get("author")),
            status=_text(raw.get("status")),
        )


@dataclass(frozen=True, slots=True)
class ExportWatermark:
    """导出水印：用于文件内容留痕与审计追溯。"""

    exported_by: str
    exported_at: str
    request_id: str
    data_scope: str

    def as_fields(self) -> tuple[str, ...]:
        """返回与 ``_WATERMARK_COLUMNS`` 对齐的水印值。"""
        return (self.exported_by, self.exported_at, self.request_id, self.data_scope)


def _parse_ts(value: str, *, end_of_day: bool) -> datetime:
    """解析 ISO8601 或日期文本；失败抛 ``ValueError``（附字段名）。"""
    text = value.strip()
    if not text:
        raise ValueError("时间范围不能为空")
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"时间格式无效：{value}") from exc
    if len(text) == 10:  # 纯日期：起点取 00:00，终点取 23:59:59.999999
        parsed = datetime.combine(parsed.date(), time.max if end_of_day else time.min)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _created_at(row: ReportRow) -> datetime | None:
    """解析报告生成时间；无值或非法时返回 ``None``（不参与范围命中）。"""
    if not row.created_at:
        return None
    try:
        parsed = datetime.fromisoformat(row.created_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def query_reports(
    reports: Sequence[Mapping[str, object]],
    *,
    start: str | None = None,
    end: str | None = None,
    equipment_id: str | None = None,
    report_type: str | None = None,
) -> list[ReportRow]:
    """按时间范围、设备与类型过滤报告（只读，不修改源数据）。

    参数:
        reports: 既有报告仓储记录（演示数据或真实仓储映射）。
        start: 起始时间（含），ISO8601 或 ``YYYY-MM-DD``。
        end: 结束时间（含），``YYYY-MM-DD`` 自动扩展到当日末。
        equipment_id: 设备编号精确过滤。
        report_type: 报告类型精确过滤。

    异常:
        ValueError: 时间文本非法，由路由转 400。
    """
    start_dt = _parse_ts(start, end_of_day=False) if start else None
    end_dt = _parse_ts(end, end_of_day=True) if end else None
    if start_dt and end_dt and start_dt > end_dt:
        raise ValueError("起始时间不能晚于结束时间")

    matched: list[ReportRow] = []
    for raw in reports:
        row = ReportRow.from_mapping(raw)
        if equipment_id and row.equipment_id != equipment_id:
            continue
        if report_type and row.report_type != report_type:
            continue
        created = _created_at(row)
        if start_dt is not None and (created is None or created < start_dt):
            continue
        if end_dt is not None and (created is None or created > end_dt):
            continue
        matched.append(row)
    return matched


def build_scope(
    rows: Sequence[ReportRow],
    *,
    start: str | None = None,
    end: str | None = None,
    equipment_id: str | None = None,
    report_type: str | None = None,
) -> str:
    """构造数据范围描述，写入水印与审计详情。"""
    return (
        f"reports={len(rows)}; equipment={equipment_id or 'all'}; "
        f"type={report_type or 'all'}; time={start or '-'}~{end or '-'}"
    )


def _csv_value(row: ReportRow, watermark: ExportWatermark) -> tuple[str, ...]:
    """返回单行 CSV 值（报告字段 + 水印）。"""
    return (
        row.report_id,
        row.title,
        row.report_type,
        row.equipment_id,
        row.period,
        row.created_at,
        row.author,
        row.status,
        *watermark.as_fields(),
    )


def to_csv(rows: Sequence[ReportRow], watermark: ExportWatermark) -> bytes:
    """生成 UTF-8 with BOM 的 CSV，可被 csv 模块/pandas 解析。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        writer.writerow(_csv_value(row, watermark))
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/>'
    "</Relationships>"
)


def _paragraph(text: str, *, bold: bool = False, size: int | None = None) -> str:
    """生成 Word 段落 XML。"""
    props = ""
    if bold or size:
        run_props = ("<w:b/>" if bold else "") + (f'<w:sz w:val="{size}"/>' if size else "")
        props = f"<w:rPr>{run_props}</w:rPr>"
    return f'<w:p><w:r>{props}<w:t xml:space="preserve">{xml_escape(text)}</w:t></w:r></w:p>'


def _cell(text: str, *, bold: bool = False) -> str:
    """生成 Word 表格单元格 XML。"""
    return (
        f'<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr>{_paragraph(text, bold=bold)}</w:tc>'
    )


def _docx_document_xml(rows: Sequence[ReportRow], watermark: ExportWatermark) -> str:
    """生成最小 OOXML 正文：标题 + 表格 + 水印段落。"""
    headers = CSV_COLUMNS[: -len(_WATERMARK_COLUMNS)]
    header_row = "<w:tr>" + "".join(_cell(name, bold=True) for name in headers) + "</w:tr>"
    body_rows = []
    for row in rows:
        values = _csv_value(row, watermark)[: len(headers)]
        body_rows.append("<w:tr>" + "".join(_cell(value) for value in values) + "</w:tr>")
    table = (
        '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
        "<w:tblBorders>"
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        "</w:tblBorders></w:tblPr>"
        f"{header_row}{''.join(body_rows)}</w:tbl>"
    )
    watermark_lines = [
        "导出水印（审计追溯）",
        f"导出人：{watermark.exported_by}",
        f"导出时间：{watermark.exported_at}",
        f"请求编号：{watermark.request_id}",
        f"数据范围：{watermark.data_scope}",
    ]
    watermark_xml = "".join(_paragraph(line) for line in watermark_lines)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        f"{_paragraph('报告导出清单', bold=True, size=32)}"
        f"{table}"
        f"{watermark_xml}"
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
        "</w:body></w:document>"
    )


def to_docx(rows: Sequence[ReportRow], watermark: ExportWatermark) -> bytes:
    """生成最小可解析 ``.docx``（标准库 zipfile，无新增依赖）。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _RELS)
        archive.writestr("word/document.xml", _docx_document_xml(rows, watermark))
    return buffer.getvalue()


def render_print_html(
    rows: Sequence[ReportRow],
    watermark: ExportWatermark,
    *,
    title: str = "报告导出清单",
) -> str:
    """生成无 JS 依赖的打印友好 HTML（服务端完整渲染）。"""
    head_cells = "".join(f'<th scope="col">{escape(name)}</th>' for name in CSV_COLUMNS)
    body = []
    for row in rows:
        cells = "".join(f"<td>{escape(value)}</td>" for value in _csv_value(row, watermark))
        body.append(f"<tr>{cells}</tr>")
    watermark_html = (
        '<footer class="print-watermark" data-watermark="export">'
        f"<p>导出人：{escape(watermark.exported_by)}</p>"
        f"<p>导出时间：{escape(watermark.exported_at)}</p>"
        f"<p>请求编号：{escape(watermark.request_id)}</p>"
        f"<p>数据范围：{escape(watermark.data_scope)}</p>"
        "</footer>"
    )
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        f"<title>{escape(title)}</title>"
        '<link rel="stylesheet" href="/static/css/print.css">'
        '</head><body><main class="print-report">'
        f"<h1>{escape(title)}</h1>"
        '<table class="print-table"><thead><tr>'
        f"{head_cells}</tr></thead><tbody>{''.join(body)}</tbody></table>"
        f"{watermark_html}"
        "</main></body></html>"
    )
