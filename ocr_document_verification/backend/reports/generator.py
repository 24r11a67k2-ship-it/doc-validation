import csv
import io
import json
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _build_report_payload(record: dict[str, Any]) -> dict[str, Any]:
    summary = (record.get("comparison_result") or {}).get("summary") or {}
    return {
        "comparison_id": record.get("id"),
        "timestamp": record.get("compared_at") or record.get("updated_at") or record.get("created_at"),
        "document_a_filename": record.get("doc_a_filename"),
        "document_b_filename": record.get("doc_b_filename"),
        "schema_name": record.get("schema_name"),
        "schema_slug": record.get("schema_slug"),
        "schema_version": record.get("schema_version"),
        "ocr_confidence_a": record.get("doc_a_ocr_confidence"),
        "ocr_confidence_b": record.get("doc_b_ocr_confidence"),
        "ocr_confidence_note": "OCR confidence reflects text recognition clarity only and does not prove document authenticity.",
        "match_percentage": record.get("match_percentage"),
        "overall_status": record.get("verification_status"),
        "overall_reasons": summary.get("overall_reasons", []),
        "review_decision": record.get("review_status"),
        "review_notes": record.get("review_notes"),
        "summary": summary,
        "extracted_fields_a": record.get("doc_a_extracted_fields") or {},
        "extracted_fields_b": record.get("doc_b_extracted_fields") or {},
        "normalized_fields_a": record.get("doc_a_normalized_fields") or {},
        "normalized_fields_b": record.get("doc_b_normalized_fields") or {},
        "validation_errors": (
            ((record.get("doc_a_validation") or {}).get("errors") or [])
            + ((record.get("doc_b_validation") or {}).get("errors") or [])
        ),
        "comparison_rows": (record.get("comparison_result") or {}).get("rows") or [],
        "manual_corrections": record.get("manual_corrections") or [],
    }


def generate_json_report(record: dict[str, Any]) -> bytes:
    payload = _build_report_payload(record)
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode("utf-8")


def generate_csv_report(record: dict[str, Any]) -> bytes:
    payload = _build_report_payload(record)
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["OCR Document Verification & Comparison Report"])
    writer.writerow(["Comparison ID", payload["comparison_id"]])
    writer.writerow(["Timestamp", payload["timestamp"]])
    writer.writerow(["Document A (Reference)", payload["document_a_filename"]])
    writer.writerow(["Document B (Verification)", payload["document_b_filename"]])
    writer.writerow(["Schema", f"{payload['schema_name']} (v{payload['schema_version']})"])
    writer.writerow(["Overall Verification Status", payload["overall_status"]])
    match_pct = payload["match_percentage"]
    writer.writerow(["Match Percentage", f"{match_pct:.2f}%" if match_pct is not None else "N/A"])
    writer.writerow(["OCR Confidence A", payload["ocr_confidence_a"] if payload["ocr_confidence_a"] is not None else "N/A (Digital)"])
    writer.writerow(["OCR Confidence B", payload["ocr_confidence_b"] if payload["ocr_confidence_b"] is not None else "N/A (Digital)"])
    writer.writerow(["Review Decision", payload["review_decision"] or "None"])
    writer.writerow(["Manual Review Notes", payload["review_notes"] or ""])
    writer.writerow([])

    writer.writerow([
        "Field",
        "Document A Raw",
        "Document A Normalized",
        "Document B Raw",
        "Document B Normalized",
        "Status",
        "Similarity %",
        "Notes",
    ])
    for row in payload["comparison_rows"]:
        writer.writerow([
            row.get("label") or row.get("field_name"),
            row.get("document_a_raw") if row.get("document_a_raw") is not None else "Missing",
            row.get("document_a_normalized") if row.get("document_a_normalized") is not None else "",
            row.get("document_b_raw") if row.get("document_b_raw") is not None else "Missing",
            row.get("document_b_normalized") if row.get("document_b_normalized") is not None else "",
            row.get("status"),
            row.get("similarity_score") if row.get("similarity_score") is not None else "",
            row.get("note", ""),
        ])

    if payload["validation_errors"]:
        writer.writerow([])
        writer.writerow(["Validation Errors"])
        writer.writerow(["Document", "Field", "Original Value", "Error Type", "Severity", "Description", "Expected Format"])
        for err in payload["validation_errors"]:
            writer.writerow([
                err.get("document"),
                err.get("field_name"),
                err.get("original_value"),
                err.get("error_type"),
                err.get("severity"),
                err.get("error_description"),
                err.get("expected_format"),
            ])

    return buf.getvalue().encode("utf-8-sig")


def _status_color(status: str) -> colors.Color:
    if status == "MATCH":
        return colors.HexColor("#15803d")
    if status in ("MISMATCH", "INVALID"):
        return colors.HexColor("#b91c1c")
    return colors.HexColor("#c2410c")


def generate_pdf_report(record: dict[str, Any]) -> bytes:
    payload = _build_report_payload(record)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=1.4 * cm,
        rightMargin=1.4 * cm,
        topMargin=1.3 * cm,
        bottomMargin=1.3 * cm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=12,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8, leading=10)
    note_style = ParagraphStyle("Note", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#475569"))

    story = [
        Paragraph("OCR Document Verification &amp; Comparison Report", title_style),
        Paragraph(f"Comparison ID: <b>{payload['comparison_id']}</b> | Generated: {payload['timestamp'] or 'N/A'}", note_style),
        Spacer(1, 8),
    ]

    match_pct = payload["match_percentage"]
    match_text = f"{match_pct:.2f}%" if match_pct is not None else "N/A"
    summary = payload["summary"]

    meta_data = [
        ["Document A (Reference)", str(payload["document_a_filename"] or ""), "Schema & Version", f"{payload['schema_name']} (v{payload['schema_version']})"],
        ["Document B (Verification)", str(payload["document_b_filename"] or ""), "Overall Status", str(payload["overall_status"] or "N/A")],
        ["Match Percentage", match_text, "Fields Checked / Matched", f"{summary.get('total_fields_checked', 0)} / {summary.get('matched_fields', 0)}"],
        ["OCR Confidence A", str(payload["ocr_confidence_a"]) if payload["ocr_confidence_a"] is not None else "Digital / N/A", "OCR Confidence B", str(payload["ocr_confidence_b"]) if payload["ocr_confidence_b"] is not None else "Digital / N/A"],
        ["Review Decision", str(payload["review_decision"] or "Pending"), "Manual Review Notes", str(payload["review_notes"] or "None")],
    ]
    meta_table = Table(meta_data, colWidths=[4.2 * cm, 9.2 * cm, 4.4 * cm, 8.8 * cm])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_table)

    if payload["overall_reasons"]:
        story.append(Spacer(1, 6))
        story.append(Paragraph("<b>Status Rationale:</b> " + " ".join(payload["overall_reasons"]), note_style))

    story.append(Paragraph("Field-by-Field Comparison", heading_style))
    comp_data = [[
        Paragraph("<b>Field</b>", cell_style),
        Paragraph("<b>Doc A (Raw → Normalized)</b>", cell_style),
        Paragraph("<b>Doc B (Raw → Normalized)</b>", cell_style),
        Paragraph("<b>Status</b>", cell_style),
        Paragraph("<b>Notes</b>", cell_style),
    ]]
    comp_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]
    for idx, row in enumerate(payload["comparison_rows"], start=1):
        a_txt = f"{row.get('document_a_raw') if row.get('document_a_raw') is not None else 'Missing'}"
        if row.get("document_a_normalized") is not None:
            a_txt += f" → {row['document_a_display']}"
        b_txt = f"{row.get('document_b_raw') if row.get('document_b_raw') is not None else 'Missing'}"
        if row.get("document_b_normalized") is not None:
            b_txt += f" → {row['document_b_display']}"
        status = str(row.get("status", ""))
        comp_data.append([
            Paragraph(str(row.get("label") or row.get("field_name")), cell_style),
            Paragraph(a_txt, cell_style),
            Paragraph(b_txt, cell_style),
            Paragraph(f"<b>{status}</b>", ParagraphStyle("Stat", parent=cell_style, textColor=_status_color(status))),
            Paragraph(str(row.get("note", "")), cell_style),
        ])
        if idx % 2 == 0:
            comp_style.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor("#f8fafc")))

    comp_table = Table(comp_data, colWidths=[3.8 * cm, 6.2 * cm, 6.2 * cm, 3.3 * cm, 7.1 * cm], repeatRows=1)
    comp_table.setStyle(TableStyle(comp_style))
    story.append(comp_table)

    if payload["validation_errors"]:
        story.append(Paragraph("Schema Validation Errors", heading_style))
        err_data = [[
            Paragraph("<b>Doc</b>", cell_style),
            Paragraph("<b>Field</b>", cell_style),
            Paragraph("<b>Original Value</b>", cell_style),
            Paragraph("<b>Type</b>", cell_style),
            Paragraph("<b>Severity</b>", cell_style),
            Paragraph("<b>Description</b>", cell_style),
            Paragraph("<b>Expected Format</b>", cell_style),
        ]]
        for err in payload["validation_errors"]:
            err_data.append([
                Paragraph(str(err.get("document", "")), cell_style),
                Paragraph(str(err.get("field_name", "")), cell_style),
                Paragraph(str(err.get("original_value", "")), cell_style),
                Paragraph(str(err.get("error_type", "")), cell_style),
                Paragraph(str(err.get("severity", "")), cell_style),
                Paragraph(str(err.get("error_description", "")), cell_style),
                Paragraph(str(err.get("expected_format", "")), cell_style),
            ])
        err_table = Table(err_data, colWidths=[1.3 * cm, 3.0 * cm, 3.2 * cm, 3.8 * cm, 2.0 * cm, 8.3 * cm, 5.0 * cm], repeatRows=1)
        err_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7f1d1d")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#fecaca")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(err_table)

    if payload["manual_corrections"]:
        story.append(Paragraph("Manual Corrections Log", heading_style))
        cor_data = [[
            Paragraph("<b>Doc</b>", cell_style),
            Paragraph("<b>Field</b>", cell_style),
            Paragraph("<b>Previous</b>", cell_style),
            Paragraph("<b>Updated</b>", cell_style),
            Paragraph("<b>Reviewer</b>", cell_style),
            Paragraph("<b>Timestamp</b>", cell_style),
        ]]
        for c in payload["manual_corrections"]:
            cor_data.append([
                Paragraph(str(c.get("document", "")), cell_style),
                Paragraph(str(c.get("field_name", "")), cell_style),
                Paragraph(str(c.get("previous_value", "")), cell_style),
                Paragraph(str(c.get("updated_value", "")), cell_style),
                Paragraph(str(c.get("reviewer_id", "")), cell_style),
                Paragraph(str(c.get("timestamp", "")), cell_style),
            ])
        cor_table = Table(cor_data, colWidths=[1.5 * cm, 4.0 * cm, 5.2 * cm, 5.2 * cm, 4.5 * cm, 6.2 * cm], repeatRows=1)
        cor_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(cor_table)

    story.append(Spacer(1, 10))
    story.append(Paragraph(payload["ocr_confidence_note"], note_style))

    doc.build(story)
    return buf.getvalue()
