import logging
import time
from copy import deepcopy
from typing import Any

from django.conf import settings

from extraction import extract_fields_from_text
from normalization import normalize_document
from ocr import TesseractNotInstalledError, extract_document_text
from storage import get_storage_adapter
from validation import validate_document

logger = logging.getLogger(__name__)


def _collect_existing_identifiers(adapter, doc: dict[str, Any], schema: dict[str, Any]) -> dict[str, set[str]]:
    """
    Build lookup of existing unique_identifier values within the configured scope
    (e.g., institution + category_and_schema) excluding the current document.
    """
    fields = schema.get("fields", {})
    unique_fields = [fname for fname, fdef in fields.items() if fdef.get("unique_identifier")]
    if not unique_fields:
        return {}

    scope = (schema.get("config") or {}).get("duplicate_scope") or settings.DEFAULT_DUPLICATE_SCOPE
    existing: dict[str, set[str]] = {f: set() for f in unique_fields}
    current_id = str(doc["document_id"])

    for other in adapter.list_documents(include_text=False):
        if str(other["document_id"]) == current_id:
            continue
        if other.get("processing_status") in ("PROCESSING_FAILED", "REJECTED"):
            continue
        if scope == "category_and_schema":
            if other.get("document_category") != doc.get("document_category") or other.get("schema_id") != doc.get("schema_id"):
                continue
        elif scope == "institution":
            if other.get("institution") != doc.get("institution"):
                continue

        norm = other.get("normalized_fields") or {}
        for uf in unique_fields:
            val = norm.get(uf)
            if val is not None and str(val).strip() != "":
                existing[uf].add(str(val).strip().lower())
    return existing


def process_single_document(document_id: str, actor: str = "system") -> dict[str, Any]:
    """
    Execute the full single-document validation & normalization pipeline:
    extract -> map fields -> normalize -> validate -> persist -> append audit events.
    Never logs sensitive document contents.
    """
    adapter = get_storage_adapter()
    doc = adapter.get_document(document_id)
    if not doc:
        raise FileNotFoundError(f"Document '{document_id}' not found.")

    schema = doc["schema_snapshot"]
    schema_fields = schema.get("fields", {})
    schema_cfg = schema.get("config") or {}
    country = schema_cfg.get("country") or settings.DEFAULT_COUNTRY
    country_code = schema_cfg.get("country_code") or settings.DEFAULT_COUNTRY_CODE

    start = time.perf_counter()
    adapter.update_document(document_id, {"processing_status": "PROCESSING", "error_message": ""})
    adapter.append_audit_event(
        document_id=document_id,
        event_type="OCR_STARTED",
        actor=actor,
        summary=f"Started text extraction for {doc['file_name']}.",
        details={"schema_id": doc["schema_id"], "schema_version": doc["schema_version"]},
    )

    try:
        local_path = adapter.get_local_path(doc["storage_object_key"])
        ext_res = extract_document_text(local_path, doc["file_name"])
    except TesseractNotInstalledError as exc:
        elapsed = int((time.perf_counter() - start) * 1000)
        updated = adapter.update_document(
            document_id,
            {
                "processing_status": "PROCESSING_FAILED",
                "processing_time_ms": elapsed,
                "error_message": str(exc),
            },
        )
        adapter.append_audit_event(
            document_id=document_id,
            event_type="PROCESSING_FAILED",
            actor=actor,
            summary="OCR required but Tesseract is not installed.",
            details={"error_code": "TESSERACT_NOT_INSTALLED"},
        )
        return updated
    except Exception as exc:
        elapsed = int((time.perf_counter() - start) * 1000)
        logger.error("Document processing failed for id=%s: %s", document_id, type(exc).__name__)
        updated = adapter.update_document(
            document_id,
            {
                "processing_status": "PROCESSING_FAILED",
                "processing_time_ms": elapsed,
                "error_message": str(exc),
            },
        )
        adapter.append_audit_event(
            document_id=document_id,
            event_type="PROCESSING_FAILED",
            actor=actor,
            summary=f"Processing failed: {type(exc).__name__}",
        )
        return updated

    adapter.append_audit_event(
        document_id=document_id,
        event_type="OCR_COMPLETED",
        actor=actor,
        summary=f"Text extraction finished via {ext_res['extraction_method']}.",
        details={"method": ext_res["extraction_method"], "ocr_used": ext_res["ocr_used"], "ocr_confidence": ext_res["ocr_confidence"]},
    )

    # Field extraction
    field_res = extract_fields_from_text(ext_res["full_text"], schema_fields, ext_res.get("low_confidence_words"))
    extracted_fields = field_res["fields"]
    adapter.append_audit_event(
        document_id=document_id,
        event_type="FIELD_EXTRACTION_COMPLETED",
        actor=actor,
        summary=f"Mapped {len(extracted_fields)} schema field(s).",
        details={"fields_found": list(extracted_fields.keys()), "conflict_count": len(field_res["conflicts"])},
    )

    # Normalization
    normalized_fields, norm_meta = normalize_document(schema_fields, extracted_fields, country=country, country_code=country_code)
    adapter.append_audit_event(
        document_id=document_id,
        event_type="NORMALIZATION_COMPLETED",
        actor=actor,
        summary="Normalized extracted fields into canonical structure.",
        details={"country": country},
    )

    # Validation (with configurable duplicate scope)
    existing_ids = _collect_existing_identifiers(adapter, doc, schema)
    val_res = validate_document(
        schema=schema,
        extracted_fields=extracted_fields,
        normalized_values=normalized_fields,
        normalization_meta=norm_meta,
        existing_identifiers=existing_ids,
    )
    elapsed = int((time.perf_counter() - start) * 1000)
    final_status = val_res["status"]

    updated = adapter.update_document(
        document_id,
        {
            "extraction_method": ext_res["extraction_method"],
            "ocr_used": ext_res["ocr_used"],
            "ocr_confidence": ext_res["ocr_confidence"],
            "extracted_text": ext_res["full_text"],
            "extraction_meta": {
                "pages": ext_res["pages"],
                "low_confidence_words": ext_res["low_confidence_words"],
                "conflicts": field_res["conflicts"],
                "unmapped_fields": field_res["unmapped_fields"],
            },
            "extracted_fields": extracted_fields,
            "original_extracted_fields": deepcopy(extracted_fields),
            "normalized_fields": normalized_fields,
            "normalization_meta": norm_meta,
            "validation_result": val_res,
            "validation_errors": val_res["errors"],
            "processing_status": final_status,
            "processing_time_ms": elapsed,
            "error_message": "",
        },
    )

    adapter.append_audit_event(
        document_id=document_id,
        event_type="VALIDATION_COMPLETED",
        actor=actor,
        summary=f"Validation finished with status {final_status} ({val_res['blocking_error_count']} error(s), {val_res['warning_count']} warning(s)).",
        details={
            "status": final_status,
            "valid_fields": val_res["valid_fields"],
            "invalid_fields": val_res["invalid_fields"],
            "missing_fields": val_res["missing_fields"],
            "review_fields": val_res["review_fields"],
        },
    )

    if val_res["errors"]:
        adapter.append_audit_event(
            document_id=document_id,
            event_type="VALIDATION_ERROR_DETECTED",
            actor=actor,
            summary=f"Detected {len(val_res['errors'])} validation issue(s).",
            details={"error_types": [e["error_type"] for e in val_res["errors"]]},
        )

    if final_status == "NEEDS_REVIEW":
        adapter.append_audit_event(
            document_id=document_id,
            event_type="MANUAL_REVIEW_REQUESTED",
            actor=actor,
            summary="Queued document for manual review due to validation errors or warnings.",
        )

    return updated


def revalidate_after_correction(
    document_id: str,
    corrections: list[dict[str, Any]],
    reviewer_id: str,
    reason: str = "",
) -> dict[str, Any]:
    """
    Apply reviewer field corrections separately while preserving original OCR output.
    """
    adapter = get_storage_adapter()
    doc = adapter.get_document(document_id)
    if not doc:
        raise FileNotFoundError(f"Document '{document_id}' not found.")

    schema = doc["schema_snapshot"]
    schema_fields = schema.get("fields", {})
    schema_cfg = schema.get("config") or {}
    country = schema_cfg.get("country") or settings.DEFAULT_COUNTRY
    country_code = schema_cfg.get("country_code") or settings.DEFAULT_COUNTRY_CODE

    working = deepcopy(doc.get("extracted_fields") or {})
    corr_log = list(doc.get("manual_corrections") or [])
    from datetime import datetime, timezone
    now_iso = datetime.now(timezone.utc).isoformat()

    for c in corrections:
        fname = str(c.get("field") or c.get("field_name") or "").strip()
        new_val = c.get("updated_value")
        if fname not in schema_fields:
            continue
        prev_val = (working.get(fname) or {}).get("raw_value")
        if prev_val == new_val:
            continue
        entry = dict(working.get(fname) or {"field": fname, "source_label": "Manual Review"})
        entry["raw_value"] = new_val if new_val != "" else None
        entry["low_confidence"] = False
        entry["conflicting"] = False
        entry["manually_corrected"] = True
        working[fname] = entry

        log_entry = {
            "reviewer_id": reviewer_id,
            "timestamp": now_iso,
            "field": fname,
            "previous_value": prev_val,
            "updated_value": new_val,
            "reason": reason or c.get("reason") or "Manual correction",
        }
        corr_log.append(log_entry)
        adapter.append_audit_event(
            document_id=document_id,
            event_type="REVIEWER_CORRECTED_FIELD",
            actor=reviewer_id,
            summary=f"Corrected field '{fname}'.",
            previous_values={fname: prev_val},
            updated_values={fname: new_val},
            details={"reason": log_entry["reason"]},
        )

    normalized, norm_meta = normalize_document(schema_fields, working, country=country, country_code=country_code)
    existing_ids = _collect_existing_identifiers(adapter, doc, schema)
    val_res = validate_document(schema, working, normalized, norm_meta, existing_identifiers=existing_ids)

    return adapter.update_document(
        document_id,
        {
            "extracted_fields": working,
            "normalized_fields": normalized,
            "normalization_meta": norm_meta,
            "validation_result": val_res,
            "validation_errors": val_res["errors"],
            "processing_status": val_res["status"],
            "manual_corrections": corr_log,
            "reviewer_id": reviewer_id,
        },
    )
