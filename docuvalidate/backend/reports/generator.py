import csv
import io
import json
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_report_payload(doc: dict[str, Any]) -> dict[str, Any]:
    val = doc.get("validation_result") or {}
    return {
        "document_id": doc.get("document_id"),
        "file_name": doc.get("file_name"),
        "document_category": doc.get("document_category"),
        "schema_id": doc.get("schema_id"),
        "schema_version": doc.get("schema_version"),
        "processing_status": doc.get("processing_status"),
        "extraction_method": doc.get("extraction_method"),
        "ocr_confidence": doc.get("ocr_confidence"),
        "processing_time_ms": doc.get("processing_time_ms"),
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
        "summary": {
            "total_applicable_fields": val.get("total_applicable_fields", 0),
            "valid_fields": val.get("valid_fields", 0),
            "invalid_fields": val.get("invalid_fields", 0),
            "missing_fields": val.get("missing_fields", 0),
            "review_fields": val.get("review_fields", 0),
            "blocking_error_count": val.get("blocking_error_count", 0),
            "warning_count": val.get("warning_count", 0),
        },
        "field_results": val.get("field_results", []),
        "validation_errors": val.get("errors", []),
        "normalized_fields": doc.get("normalized_fields") or {},
        "review_notes": doc.get("review_notes", ""),
        "corrections": doc.get("manual_corrections") or [],
    }


def generate_json_report(doc: dict[str, Any]) -> bytes:
    return json.dumps(build_report_payload(doc), indent=2, ensure_ascii=False, default=str).encode("utf-8")


def generate_csv_report(doc: dict[str, Any]) -> bytes:
    p = build_report_payload(doc)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["DocuValidate - Document Validation Report"])
    w.writerow(["Document ID", p["document_id"]])
    w.writerow(["File Name", p["file_name"]])
    w.writerow(["Category", p["document_category"]])
    w.writerow(["Schema", f"{p['schema_id']} v{p['schema_version']}"])
    w.writerow(["Status", p["processing_status"]])
    w.writerow(["Extraction Method", p["extraction_method"]])
    w.writerow(["OCR Confidence", p["ocr_confidence"] if p["ocr_confidence"] is not None else "N/A (Digital)"])
    w.writerow(["Processing Time (ms)", p["processing_time_ms"]])
    w.writerow([])
    w.writerow(["Field", "Extracted Value", "Normalized Value", "Status", "Errors"])
    for r in p["field_results"]:
        err_txt = "; ".join(e.get("message", "") for e in r.get("errors", []))
        w.writerow([
            r.get("label") or r.get("field"),
            r.get("extracted_value") if r.get("extracted_value") is not None else "Missing",
            r.get("normalized_value") if r.get("normalized_value") is not None else "",
            r.get("status"),
            err_txt,
        ])
    return buf.getvalue().encode("utf-8-sig")


def _badge_color(status: str):
    if status == "VALID":
        return colors.HexColor("#15803d")
    if status == "INVALID":
        return colors.HexColor("#b91c1c")
    return colors.HexColor("#c2410c")


def generate_pdf_report(doc: dict[str, Any]) -> bytes:
    p = build_report_payload(doc)
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    title_st = ParagraphStyle("T", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#0f172a"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor("#0f766e"), spaceBefore=12, spaceAfter=6)
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=8.5, leading=11)

    story = [
        Paragraph("DocuValidate — Document Validation Report", title_st),
        Paragraph(f"Document ID: <b>{p['document_id']}</b> | File: <b>{p['file_name']}</b>", cell),
        Spacer(1, 8),
    ]

    sm = p["summary"]
    meta = [
        ["Category", str(p["document_category"]), "Status", str(p["processing_status"])],
        ["Schema", f"{p['schema_id']} (v{p['schema_version']})", "Extraction Method", str(p["extraction_method"] or "N/A")],
        ["OCR Confidence", f"{p['ocr_confidence']}%" if p["ocr_confidence"] is not None else "Digital / N/A", "Processing Time", f"{p['processing_time_ms'] or 0} ms"],
        ["Valid / Invalid", f"{sm['valid_fields']} / {sm['invalid_fields']}", "Missing / Review", f"{sm['missing_fields']} / {sm['review_fields']}"],
    ]
    t = Table(meta, colWidths=[3.5 * cm, 5.5 * cm, 3.8 * cm, 5.2 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)

    story.append(Paragraph("Field-Level Validation Results", h2))
    rows = [[
        Paragraph("<b>Field</b>", cell),
        Paragraph("<b>Extracted Value</b>", cell),
        Paragraph("<b>Normalized Value</b>", cell),
        Paragraph("<b>Status</b>", cell),
        Paragraph("<b>Error / Note</b>", cell),
    ]]
    for r in p["field_results"]:
        st = str(r.get("status", ""))
        err_txt = "; ".join(e.get("message", "") for e in r.get("errors", [])) or "Valid"
        rows.append([
            Paragraph(str(r.get("label") or r.get("field")), cell),
            Paragraph(str(r.get("extracted_value") if r.get("extracted_value") is not None else "Missing"), cell),
            Paragraph(str(r.get("normalized_value") if r.get("normalized_value") is not None else "—"), cell),
            Paragraph(f"<b>{st}</b>", ParagraphStyle("S", parent=cell, textColor=_badge_color(st))),
            Paragraph(err_txt, cell),
        ])
    ft = Table(rows, colWidths=[2.8 * cm, 3.7 * cm, 3.7 * cm, 2.2 * cm, 5.6 * cm], repeatRows=1)
    ft.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(ft)

    story.append(Paragraph("Normalized Canonical JSON", h2))
    story.append(Paragraph(f"<font face='Courier' size='8'>{json.dumps(p['normalized_fields'], ensure_ascii=False)}</font>", cell))

    pdf.build(story)
    return buf.getvalue()
