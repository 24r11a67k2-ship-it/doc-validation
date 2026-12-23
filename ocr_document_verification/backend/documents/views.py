from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import uuid

from django.conf import settings
from django.http import FileResponse, HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from comparison import compare_documents
from extraction import extract_fields_from_text
from normalization import normalize_document_fields
from ocr import TesseractNotInstalledError, extract_document_text, get_ocr_status
from reports import generate_csv_report, generate_json_report, generate_pdf_report
from storage import get_repository
from validation import validate_document

from .file_storage import resolve_private_path, save_private_bytes, save_private_file
from .samples import SAMPLE_PAIRS


def _now_value():
    """Return datetime for SQLite ORM or ISO string for DynamoDB."""
    if get_repository().backend_name == "dynamodb":
        return datetime.now(timezone.utc).isoformat()
    return datetime.now(timezone.utc)


def _strip_private_keys(record: dict) -> dict:
    """Never expose internal filesystem storage paths to API clients."""
    clean = dict(record)
    clean.pop("doc_a_storage_key", None)
    clean.pop("doc_b_storage_key", None)
    return clean


@api_view(["GET"])
def health_check(request):
    repo = get_repository()
    return Response(
        {
            "status": "ok",
            "storage_backend": repo.backend_name,
            "ocr": get_ocr_status(),
            "allowed_formats": sorted(settings.ALLOWED_EXTENSIONS),
            "default_fuzzy_threshold": settings.DEFAULT_FUZZY_THRESHOLD,
            "low_confidence_threshold": settings.OCR_LOW_CONFIDENCE_THRESHOLD,
        }
    )


@api_view(["GET", "POST"])
def schemas_view(request):
    repo = get_repository()
    if request.method == "GET":
        return Response({"schemas": repo.list_schemas()})

    payload = request.data
    name = (payload.get("name") or "").strip()
    fields = payload.get("fields") or []
    if not name:
        return Response({"error": "Schema name is required."}, status=status.HTTP_400_BAD_REQUEST)
    if not isinstance(fields, list) or len(fields) == 0:
        return Response({"error": "At least one field definition is required."}, status=status.HTTP_400_BAD_REQUEST)

    validated_fields = []
    seen_names = set()
    for f in fields:
        fname = str(f.get("name", "")).strip().lower().replace(" ", "_")
        if not fname:
            return Response({"error": "Each field must have a valid field name."}, status=status.HTTP_400_BAD_REQUEST)
        if fname in seen_names:
            return Response({"error": f"Duplicate field name '{fname}'."}, status=status.HTTP_400_BAD_REQUEST)
        seen_names.add(fname)
        aliases = f.get("aliases") or []
        if isinstance(aliases, str):
            aliases = [a.strip() for a in aliases.split(",") if a.strip()]
        validated_fields.append(
            {
                "name": fname,
                "label": str(f.get("label") or fname.replace("_", " ").title()).strip(),
                "type": str(f.get("type") or "text").strip(),
                "required": bool(f.get("required", False)),
                "fuzzy": bool(f.get("fuzzy", False)),
                "aliases": aliases,
                "expected_format": str(f.get("expected_format") or f.get("type") or "text").strip(),
                "min_value": f.get("min_value"),
                "max_value": f.get("max_value"),
                "allowed_values": f.get("allowed_values"),
            }
        )

    try:
        created = repo.create_schema(
            {
                "name": name,
                "slug": payload.get("slug"),
                "document_type": payload.get("document_type") or "custom",
                "version": payload.get("version") or "1.0.0",
                "description": payload.get("description") or "",
                "fields": validated_fields,
                "business_rules": payload.get("business_rules") or [],
            }
        )
    except Exception as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(created, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def upload_comparison(request):
    repo = get_repository()
    doc_a = request.FILES.get("document_a")
    doc_b = request.FILES.get("document_b")
    if not doc_a or not doc_b:
        return Response(
            {"error": "Both Document A (reference) and Document B (verification) are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    schema_slug = (request.data.get("schema_slug") or request.data.get("document_type") or "invoice").strip()
    schema = repo.get_schema(schema_slug)
    if not schema:
        return Response({"error": f"Schema '{schema_slug}' was not found."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        fuzzy_threshold = float(request.data.get("fuzzy_threshold", settings.DEFAULT_FUZZY_THRESHOLD))
        fuzzy_threshold = max(0.0, min(100.0, fuzzy_threshold))
    except (ValueError, TypeError):
        fuzzy_threshold = float(settings.DEFAULT_FUZZY_THRESHOLD)

    comp_id = str(uuid.uuid4())
    try:
        key_a, mime_a, size_a = save_private_file(comp_id, "doc_a", doc_a)
        key_b, mime_b, size_b = save_private_file(comp_id, "doc_b", doc_b)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    record = repo.create_comparison(
        {
            "id": comp_id,
            "schema_slug": schema["slug"],
            "schema_name": schema["name"],
            "schema_version": schema["version"],
            "schema_snapshot": schema,
            "fuzzy_threshold": fuzzy_threshold,
            "status": "UPLOADED",
            "doc_a_filename": doc_a.name,
            "doc_a_storage_key": key_a,
            "doc_a_size": size_a,
            "doc_a_mime_type": mime_a,
            "doc_b_filename": doc_b.name,
            "doc_b_storage_key": key_b,
            "doc_b_size": size_b,
            "doc_b_mime_type": mime_b,
        }
    )

    repo.append_audit_event(
        comparison_id=comp_id,
        event_type="DOCUMENTS_UPLOADED",
        actor=request.data.get("actor", "user"),
        summary=f"Uploaded '{doc_a.name}' (Doc A) and '{doc_b.name}' (Doc B) for schema '{schema['name']}' v{schema['version']}.",
        details={
            "doc_a_filename": doc_a.name,
            "doc_a_size": size_a,
            "doc_b_filename": doc_b.name,
            "doc_b_size": size_b,
            "schema_slug": schema["slug"],
            "schema_version": schema["version"],
            "fuzzy_threshold": fuzzy_threshold,
        },
    )

    return Response(_strip_private_keys(record), status=status.HTTP_201_CREATED)


@api_view(["POST"])
def extract_comparison(request, comp_id):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison record not found."}, status=status.HTTP_404_NOT_FOUND)

    schema = record["schema_snapshot"]
    schema_fields = schema.get("fields", [])

    try:
        path_a = resolve_private_path(record["doc_a_storage_key"])
        path_b = resolve_private_path(record["doc_b_storage_key"])
        ext_a = extract_document_text(path_a, record["doc_a_filename"])
        ext_b = extract_document_text(path_b, record["doc_b_filename"])
    except TesseractNotInstalledError as exc:
        repo.append_audit_event(
            comparison_id=str(comp_id),
            event_type="OCR_FAILED",
            actor=request.data.get("actor", "system"),
            summary="OCR required but Tesseract executable is not installed.",
            details={"error": str(exc)},
        )
        return Response(
            {"error": str(exc), "error_code": "TESSERACT_NOT_INSTALLED"},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    except Exception as exc:
        return Response({"error": f"Text extraction failed: {exc}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    fields_a = extract_fields_from_text(ext_a["full_text"], schema_fields, ext_a.get("low_confidence_words"))
    fields_b = extract_fields_from_text(ext_b["full_text"], schema_fields, ext_b.get("low_confidence_words"))

    norm_a, norm_meta_a = normalize_document_fields(schema_fields, fields_a["fields"])
    norm_b, norm_meta_b = normalize_document_fields(schema_fields, fields_b["fields"])

    updated = repo.update_comparison(
        str(comp_id),
        {
            "status": "EXTRACTED",
            "doc_a_extracted_text": ext_a["full_text"],
            "doc_a_extraction_meta": {
                "pages": ext_a["pages"],
                "warnings": ext_a["warnings"],
                "note": ext_a["note"],
                "low_confidence_words": ext_a["low_confidence_words"],
                "unmapped_fields": fields_a["unmapped_fields"],
            },
            "doc_a_ocr_confidence": ext_a["ocr_confidence"],
            "doc_a_ocr_used": ext_a["ocr_used"],
            "doc_a_extracted_fields": fields_a["fields"],
            "doc_a_original_extracted_fields": deepcopy(fields_a["fields"]),
            "doc_a_normalized_fields": norm_a,
            "doc_a_normalization_meta": norm_meta_a,
            "doc_b_extracted_text": ext_b["full_text"],
            "doc_b_extraction_meta": {
                "pages": ext_b["pages"],
                "warnings": ext_b["warnings"],
                "note": ext_b["note"],
                "low_confidence_words": ext_b["low_confidence_words"],
                "unmapped_fields": fields_b["unmapped_fields"],
            },
            "doc_b_ocr_confidence": ext_b["ocr_confidence"],
            "doc_b_ocr_used": ext_b["ocr_used"],
            "doc_b_extracted_fields": fields_b["fields"],
            "doc_b_original_extracted_fields": deepcopy(fields_b["fields"]),
            "doc_b_normalized_fields": norm_b,
            "doc_b_normalization_meta": norm_meta_b,
            "extracted_at": _now_value(),
        },
    )

    repo.append_audit_event(
        comparison_id=str(comp_id),
        event_type="OCR_EXTRACTION_COMPLETED",
        actor=request.data.get("actor", "system"),
        summary=f"Extracted text and {len(fields_a['fields'])} field(s) from Doc A, {len(fields_b['fields'])} field(s) from Doc B.",
        details={
            "doc_a_ocr_used": ext_a["ocr_used"],
            "doc_a_ocr_confidence": ext_a["ocr_confidence"],
            "doc_a_fields_found": list(fields_a["fields"].keys()),
            "doc_b_ocr_used": ext_b["ocr_used"],
            "doc_b_ocr_confidence": ext_b["ocr_confidence"],
            "doc_b_fields_found": list(fields_b["fields"].keys()),
        },
    )

    return Response(_strip_private_keys(updated))


@api_view(["POST"])
def validate_comparison(request, comp_id):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison record not found."}, status=status.HTTP_404_NOT_FOUND)

    schema = record["schema_snapshot"]
    schema_fields = schema.get("fields", [])

    # Re-normalize from current extracted fields (supports manual corrections cleanly)
    norm_a, norm_meta_a = normalize_document_fields(schema_fields, record.get("doc_a_extracted_fields") or {})
    norm_b, norm_meta_b = normalize_document_fields(schema_fields, record.get("doc_b_extracted_fields") or {})

    val_a = validate_document("A", schema, record.get("doc_a_extracted_fields") or {}, norm_a, norm_meta_a)
    val_b = validate_document("B", schema, record.get("doc_b_extracted_fields") or {}, norm_b, norm_meta_b)

    updated = repo.update_comparison(
        str(comp_id),
        {
            "status": "VALIDATED",
            "doc_a_normalized_fields": norm_a,
            "doc_a_normalization_meta": norm_meta_a,
            "doc_a_validation": val_a,
            "doc_b_normalized_fields": norm_b,
            "doc_b_normalization_meta": norm_meta_b,
            "doc_b_validation": val_b,
            "validated_at": _now_value(),
        },
    )

    repo.append_audit_event(
        comparison_id=str(comp_id),
        event_type="VALIDATION_COMPLETED",
        actor=request.data.get("actor", "system"),
        summary=f"Validated Doc A ({val_a['error_count']} error(s), {val_a['warning_count']} warning(s)) and Doc B ({val_b['error_count']} error(s), {val_b['warning_count']} warning(s)).",
        details={
            "doc_a_valid": val_a["is_valid"],
            "doc_a_errors": val_a["error_count"],
            "doc_b_valid": val_b["is_valid"],
            "doc_b_errors": val_b["error_count"],
        },
    )

    return Response(_strip_private_keys(updated))


@api_view(["POST"])
def compare_comparison(request, comp_id):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison record not found."}, status=status.HTTP_404_NOT_FOUND)

    schema = record["schema_snapshot"]
    fuzzy_threshold = record.get("fuzzy_threshold", settings.DEFAULT_FUZZY_THRESHOLD)
    if "fuzzy_threshold" in request.data:
        try:
            fuzzy_threshold = max(0.0, min(100.0, float(request.data["fuzzy_threshold"])))
        except (ValueError, TypeError):
            pass

    # Ensure validation results exist
    val_a = record.get("doc_a_validation")
    val_b = record.get("doc_b_validation")
    if not val_a or not val_b:
        norm_a, norm_meta_a = normalize_document_fields(schema.get("fields", []), record.get("doc_a_extracted_fields") or {})
        norm_b, norm_meta_b = normalize_document_fields(schema.get("fields", []), record.get("doc_b_extracted_fields") or {})
        val_a = validate_document("A", schema, record.get("doc_a_extracted_fields") or {}, norm_a, norm_meta_a)
        val_b = validate_document("B", schema, record.get("doc_b_extracted_fields") or {}, norm_b, norm_meta_b)
    else:
        norm_a = record.get("doc_a_normalized_fields") or {}
        norm_b = record.get("doc_b_normalized_fields") or {}
        norm_meta_a = record.get("doc_a_normalization_meta") or {}
        norm_meta_b = record.get("doc_b_normalization_meta") or {}

    comp_result = compare_documents(
        schema=schema,
        doc_a_extracted=record.get("doc_a_extracted_fields") or {},
        doc_b_extracted=record.get("doc_b_extracted_fields") or {},
        doc_a_normalized=norm_a,
        doc_b_normalized=norm_b,
        doc_a_meta=norm_meta_a,
        doc_b_meta=norm_meta_b,
        doc_a_validation=val_a,
        doc_b_validation=val_b,
        fuzzy_threshold=fuzzy_threshold,
    )

    summary = comp_result["summary"]
    updated = repo.update_comparison(
        str(comp_id),
        {
            "status": "COMPARED",
            "fuzzy_threshold": fuzzy_threshold,
            "doc_a_normalized_fields": norm_a,
            "doc_a_normalization_meta": norm_meta_a,
            "doc_a_validation": val_a,
            "doc_b_normalized_fields": norm_b,
            "doc_b_normalization_meta": norm_meta_b,
            "doc_b_validation": val_b,
            "comparison_result": comp_result,
            "match_percentage": summary["match_percentage"],
            "verification_status": summary["overall_status"],
            "compared_at": _now_value(),
        },
    )

    repo.append_audit_event(
        comparison_id=str(comp_id),
        event_type="COMPARISON_COMPLETED",
        actor=request.data.get("actor", "system"),
        summary=f"Comparison completed: {summary['overall_status']} (Match: {summary['match_percentage'] if summary['match_percentage'] is not None else 'N/A'}%).",
        details=summary,
    )

    return Response(_strip_private_keys(updated))


@api_view(["GET"])
def list_comparisons(request):
    repo = get_repository()
    records = [_strip_private_keys(r) for r in repo.list_comparisons()]

    status_filter = (request.query_params.get("status") or "").strip().upper()
    schema_filter = (request.query_params.get("schema") or "").strip().lower()
    search = (request.query_params.get("search") or "").strip().lower()

    if status_filter:
        records = [r for r in records if (r.get("verification_status") or r.get("status") or "").upper() == status_filter]
    if schema_filter:
        records = [r for r in records if (r.get("schema_slug") or "").lower() == schema_filter]
    if search:
        records = [
            r
            for r in records
            if search in str(r.get("id", "")).lower()
            or search in str(r.get("doc_a_filename", "")).lower()
            or search in str(r.get("doc_b_filename", "")).lower()
            or search in str(r.get("schema_name", "")).lower()
        ]

    return Response({"comparisons": records, "count": len(records)})


@api_view(["GET"])
def comparison_detail(request, comp_id):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison record not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(_strip_private_keys(record))


@api_view(["GET"])
def comparison_results(request, comp_id):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison record not found."}, status=status.HTTP_404_NOT_FOUND)

    comp = record.get("comparison_result") or {}
    val_a = record.get("doc_a_validation") or {}
    val_b = record.get("doc_b_validation") or {}

    return Response(
        {
            "comparison_id": record["id"],
            "schema_name": record["schema_name"],
            "schema_slug": record["schema_slug"],
            "schema_version": record["schema_version"],
            "doc_a_filename": record["doc_a_filename"],
            "doc_b_filename": record["doc_b_filename"],
            "doc_a_ocr_confidence": record["doc_a_ocr_confidence"],
            "doc_b_ocr_confidence": record["doc_b_ocr_confidence"],
            "doc_a_ocr_used": record["doc_a_ocr_used"],
            "doc_b_ocr_used": record["doc_b_ocr_used"],
            "doc_a_extracted_text": record.get("doc_a_extracted_text", ""),
            "doc_b_extracted_text": record.get("doc_b_extracted_text", ""),
            "doc_a_extraction_meta": record.get("doc_a_extraction_meta", {}),
            "doc_b_extraction_meta": record.get("doc_b_extraction_meta", {}),
            "match_percentage": record["match_percentage"],
            "verification_status": record["verification_status"],
            "review_status": record["review_status"],
            "review_notes": record["review_notes"],
            "reviewer_id": record["reviewer_id"],
            "summary": comp.get("summary", {}),
            "rows": comp.get("rows", []),
            "validation_errors": (val_a.get("errors") or []) + (val_b.get("errors") or []),
            "doc_a_validation": val_a,
            "doc_b_validation": val_b,
            "manual_corrections": record.get("manual_corrections") or [],
            "compared_at": record.get("compared_at"),
        }
    )


@api_view(["POST"])
def review_comparison(request, comp_id):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison record not found."}, status=status.HTTP_404_NOT_FOUND)

    action = (request.data.get("action") or "correct").strip().lower()
    reviewer_id = (request.data.get("reviewer_id") or "").strip() or "reviewer"
    notes = (request.data.get("notes") or request.data.get("reason") or "").strip()
    corrections_input = request.data.get("corrections") or []

    schema = record["schema_snapshot"]
    schema_fields = schema.get("fields", [])

    # Preserve original OCR extracted fields untouched; apply corrections to active working copy
    fields_a = deepcopy(record.get("doc_a_extracted_fields") or {})
    fields_b = deepcopy(record.get("doc_b_extracted_fields") or {})
    correction_log = list(record.get("manual_corrections") or [])
    now_iso = datetime.now(timezone.utc).isoformat()

    applied_corrections = []
    for item in corrections_input:
        doc_side = str(item.get("document", "")).upper()
        fname = str(item.get("field_name", "")).strip()
        new_val = item.get("updated_value")
        if doc_side not in ("A", "B") or not fname:
            continue
        target = fields_a if doc_side == "A" else fields_b
        prev_val = (target.get(fname) or {}).get("raw_value")
        if prev_val == new_val:
            continue

        entry = dict(target.get(fname) or {"field_name": fname, "source_label": "Manual Correction"})
        entry["raw_value"] = new_val if new_val != "" else None
        entry["manually_corrected"] = True
        entry["low_confidence"] = False
        target[fname] = entry

        log_item = {
            "document": doc_side,
            "field_name": fname,
            "previous_value": prev_val,
            "updated_value": new_val,
            "reviewer_id": reviewer_id,
            "timestamp": now_iso,
        }
        correction_log.append(log_item)
        applied_corrections.append(log_item)

    if applied_corrections:
        repo.append_audit_event(
            comparison_id=str(comp_id),
            event_type="MANUAL_CORRECTION",
            actor=reviewer_id,
            summary=f"{reviewer_id} corrected {len(applied_corrections)} extracted field(s). Original OCR output preserved.",
            details={"corrections": applied_corrections},
        )

    updates: dict = {
        "doc_a_extracted_fields": fields_a,
        "doc_b_extracted_fields": fields_b,
        "manual_corrections": correction_log,
        "reviewer_id": reviewer_id,
    }

    if action in ("correct", "revalidate", "recompare") or applied_corrections:
        norm_a, norm_meta_a = normalize_document_fields(schema_fields, fields_a)
        norm_b, norm_meta_b = normalize_document_fields(schema_fields, fields_b)
        val_a = validate_document("A", schema, fields_a, norm_a, norm_meta_a)
        val_b = validate_document("B", schema, fields_b, norm_b, norm_meta_b)
        comp_result = compare_documents(
            schema=schema,
            doc_a_extracted=fields_a,
            doc_b_extracted=fields_b,
            doc_a_normalized=norm_a,
            doc_b_normalized=norm_b,
            doc_a_meta=norm_meta_a,
            doc_b_meta=norm_meta_b,
            doc_a_validation=val_a,
            doc_b_validation=val_b,
            fuzzy_threshold=record.get("fuzzy_threshold", settings.DEFAULT_FUZZY_THRESHOLD),
        )
        updates.update(
            {
                "doc_a_normalized_fields": norm_a,
                "doc_a_normalization_meta": norm_meta_a,
                "doc_a_validation": val_a,
                "doc_b_normalized_fields": norm_b,
                "doc_b_normalization_meta": norm_meta_b,
                "doc_b_validation": val_b,
                "comparison_result": comp_result,
                "match_percentage": comp_result["summary"]["match_percentage"],
                "verification_status": comp_result["summary"]["overall_status"],
                "validated_at": _now_value(),
                "compared_at": _now_value(),
            }
        )

    if action in ("approve", "approved"):
        if not notes:
            return Response({"error": "A reason/note is required when approving a comparison."}, status=status.HTTP_400_BAD_REQUEST)
        updates["review_status"] = "APPROVED"
        updates["review_notes"] = notes
        updates["reviewed_at"] = _now_value()
        repo.append_audit_event(
            comparison_id=str(comp_id),
            event_type="REVIEW_APPROVED",
            actor=reviewer_id,
            summary=f"Comparison approved by {reviewer_id}.",
            details={"reason": notes},
        )
    elif action in ("reject", "rejected"):
        if not notes:
            return Response({"error": "A reason/note is required when rejecting a comparison."}, status=status.HTTP_400_BAD_REQUEST)
        updates["review_status"] = "REJECTED"
        updates["review_notes"] = notes
        updates["reviewed_at"] = _now_value()
        repo.append_audit_event(
            comparison_id=str(comp_id),
            event_type="REVIEW_REJECTED",
            actor=reviewer_id,
            summary=f"Comparison rejected by {reviewer_id}.",
            details={"reason": notes},
        )
    elif notes:
        updates["review_notes"] = notes

    updated = repo.update_comparison(str(comp_id), updates)
    return Response(_strip_private_keys(updated))


@api_view(["GET"])
def comparison_audit(request, comp_id):
    repo = get_repository()
    events = repo.list_audit_events(comparison_id=str(comp_id))
    return Response({"comparison_id": str(comp_id), "events": events, "append_only": True})


@api_view(["GET"])
def global_audit(request):
    repo = get_repository()
    comp_id = (request.query_params.get("comparison_id") or "").strip() or None
    event_type = (request.query_params.get("event_type") or "").strip().upper()
    events = repo.list_audit_events(comparison_id=comp_id, limit=500)
    if event_type:
        events = [e for e in events if (e.get("event_type") or "").upper() == event_type]
    return Response({"events": events, "count": len(events), "append_only": True})


@api_view(["GET"])
def download_report(request, comp_id):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison record not found."}, status=status.HTTP_404_NOT_FOUND)

    fmt = (request.query_params.get("format") or "pdf").strip().lower()
    short_id = str(comp_id)[:8]

    if fmt == "json":
        content = generate_json_report(record)
        response = HttpResponse(content, content_type="application/json; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="verification_report_{short_id}.json"'
        return response
    if fmt == "csv":
        content = generate_csv_report(record)
        response = HttpResponse(content, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="verification_report_{short_id}.csv"'
        return response
    if fmt == "pdf":
        content = generate_pdf_report(record)
        response = HttpResponse(content, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="verification_report_{short_id}.pdf"'
        return response

    return Response({"error": f"Unsupported report format '{fmt}'. Use pdf, csv, or json."}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
def serve_private_document(request, comp_id, side):
    repo = get_repository()
    record = repo.get_comparison(str(comp_id))
    if not record:
        return Response({"error": "Comparison not found."}, status=status.HTTP_404_NOT_FOUND)
    side_lower = side.lower()
    if side_lower not in ("a", "b"):
        return Response({"error": "Side must be 'a' or 'b'."}, status=status.HTTP_400_BAD_REQUEST)

    key = record[f"doc_{side_lower}_storage_key"]
    filename = record[f"doc_{side_lower}_filename"]
    mime_type = record.get(f"doc_{side_lower}_mime_type") or "application/octet-stream"
    try:
        path = resolve_private_path(key)
    except PermissionError:
        return Response({"error": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
    if not path.is_file():
        return Response({"error": "File not found."}, status=status.HTTP_404_NOT_FOUND)

    response = FileResponse(path.open("rb"), content_type=mime_type)
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@api_view(["GET"])
def analytics_view(request):
    repo = get_repository()
    records = repo.list_comparisons()

    status_counts = Counter()
    review_counts = Counter()
    schema_stats = defaultdict(lambda: {"schema": "", "count": 0, "pct_sum": 0.0, "pct_count": 0})
    field_issue_counts = Counter()
    error_type_counts = Counter()
    daily_counts = defaultdict(lambda: {"date": "", "total": 0, "verified": 0, "discrepancies": 0, "review_required": 0})
    match_percentages = []

    for rec in records:
        v_status = rec.get("verification_status") or "PENDING"
        status_counts[v_status] += 1
        review_counts[rec.get("review_status") or "PENDING"] += 1

        pct = rec.get("match_percentage")
        if pct is not None:
            match_percentages.append(float(pct))

        sname = rec.get("schema_name") or rec.get("schema_slug") or "Unknown"
        schema_stats[sname]["schema"] = sname
        schema_stats[sname]["count"] += 1
        if pct is not None:
            schema_stats[sname]["pct_sum"] += float(pct)
            schema_stats[sname]["pct_count"] += 1

        created = str(rec.get("created_at") or "")[:10]
        if created:
            daily_counts[created]["date"] = created
            daily_counts[created]["total"] += 1
            if v_status == "VERIFIED":
                daily_counts[created]["verified"] += 1
            elif v_status == "DISCREPANCIES FOUND":
                daily_counts[created]["discrepancies"] += 1
            elif v_status == "MANUAL REVIEW REQUIRED":
                daily_counts[created]["review_required"] += 1

        rows = (rec.get("comparison_result") or {}).get("rows") or []
        for row in rows:
            if row.get("status") in ("MISMATCH", "MISSING_IN_A", "MISSING_IN_B", "INVALID", "REVIEW_REQUIRED"):
                field_issue_counts[row.get("label") or row.get("field_name")] += 1

        for side in ("doc_a_validation", "doc_b_validation"):
            for err in (rec.get(side) or {}).get("errors") or []:
                error_type_counts[err.get("error_type", "UNKNOWN")] += 1

    avg_match = round(sum(match_percentages) / len(match_percentages), 2) if match_percentages else None

    return Response(
        {
            "total_comparisons": len(records),
            "verified_count": status_counts.get("VERIFIED", 0),
            "discrepancies_count": status_counts.get("DISCREPANCIES FOUND", 0),
            "manual_review_count": status_counts.get("MANUAL REVIEW REQUIRED", 0),
            "average_match_percentage": avg_match,
            "status_distribution": [
                {"status": k, "count": v} for k, v in status_counts.items()
            ],
            "review_distribution": [
                {"status": k, "count": v} for k, v in review_counts.items()
            ],
            "by_schema": [
                {
                    "schema": v["schema"],
                    "count": v["count"],
                    "avg_match_percentage": round(v["pct_sum"] / v["pct_count"], 2) if v["pct_count"] else 0,
                }
                for v in schema_stats.values()
            ],
            "top_problem_fields": [
                {"field": k, "count": v} for k, v in field_issue_counts.most_common(8)
            ],
            "validation_error_types": [
                {"error_type": k, "count": v} for k, v in error_type_counts.most_common(8)
            ],
            "daily_trend": [daily_counts[d] for d in sorted(daily_counts.keys())[-14:]],
        }
    )


@api_view(["GET"])
def list_samples(request):
    samples_dir: Path = settings.SAMPLE_DOCUMENTS_DIR
    available = []
    for item in SAMPLE_PAIRS:
        path_a = samples_dir / item["doc_a"]
        path_b = samples_dir / item["doc_b"]
        if path_a.is_file() and path_b.is_file():
            available.append(
                {
                    **item,
                    "doc_a_name": path_a.name,
                    "doc_a_size": path_a.stat().st_size,
                    "doc_b_name": path_b.name,
                    "doc_b_size": path_b.stat().st_size,
                }
            )
    return Response({"samples": available})


@api_view(["POST"])
def load_sample_pair(request):
    sample_id = (request.data.get("sample_id") or "").strip()
    selected = next((s for s in SAMPLE_PAIRS if s["id"] == sample_id), None)
    if not selected:
        return Response({"error": f"Unknown sample_id '{sample_id}'."}, status=status.HTTP_404_NOT_FOUND)

    samples_dir: Path = settings.SAMPLE_DOCUMENTS_DIR
    path_a = samples_dir / selected["doc_a"]
    path_b = samples_dir / selected["doc_b"]
    if not path_a.is_file() or not path_b.is_file():
        return Response({"error": "Sample files are not available on disk."}, status=status.HTTP_404_NOT_FOUND)

    repo = get_repository()
    schema = repo.get_schema(selected["schema_slug"])
    if not schema:
        return Response({"error": f"Schema '{selected['schema_slug']}' not found."}, status=status.HTTP_400_BAD_REQUEST)

    comp_id = str(uuid.uuid4())
    key_a, mime_a, size_a = save_private_bytes(comp_id, "doc_a", path_a.name, path_a.read_bytes())
    key_b, mime_b, size_b = save_private_bytes(comp_id, "doc_b", path_b.name, path_b.read_bytes())

    record = repo.create_comparison(
        {
            "id": comp_id,
            "schema_slug": schema["slug"],
            "schema_name": schema["name"],
            "schema_version": schema["version"],
            "schema_snapshot": schema,
            "fuzzy_threshold": float(request.data.get("fuzzy_threshold", settings.DEFAULT_FUZZY_THRESHOLD)),
            "status": "UPLOADED",
            "doc_a_filename": path_a.name,
            "doc_a_storage_key": key_a,
            "doc_a_size": size_a,
            "doc_a_mime_type": mime_a,
            "doc_b_filename": path_b.name,
            "doc_b_storage_key": key_b,
            "doc_b_size": size_b,
            "doc_b_mime_type": mime_b,
        }
    )

    repo.append_audit_event(
        comparison_id=comp_id,
        event_type="DOCUMENTS_UPLOADED",
        actor=request.data.get("actor", "sample_loader"),
        summary=f"Loaded sample pair '{selected['title']}' ({path_a.name} & {path_b.name}).",
        details={"sample_id": sample_id, "schema_slug": schema["slug"]},
    )

    return Response(_strip_private_keys(record), status=status.HTTP_201_CREATED)
