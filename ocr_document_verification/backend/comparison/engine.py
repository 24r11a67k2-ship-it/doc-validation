from typing import Any

from rapidfuzz import fuzz


def _format_display_value(value: Any, field_type: str) -> str:
    if value is None or value == "":
        return "Missing"
    if field_type in ("currency_amount", "number") and isinstance(value, (int, float)):
        return f"{value:.2f}"
    return str(value)


def compare_documents(
    schema: dict[str, Any],
    doc_a_extracted: dict[str, dict[str, Any]],
    doc_b_extracted: dict[str, dict[str, Any]],
    doc_a_normalized: dict[str, Any],
    doc_b_normalized: dict[str, Any],
    doc_a_meta: dict[str, dict[str, Any]],
    doc_b_meta: dict[str, dict[str, Any]],
    doc_a_validation: dict[str, Any],
    doc_b_validation: dict[str, Any],
    fuzzy_threshold: float = 85.0,
    auto_correct_from_reference: bool = True,
) -> dict[str, Any]:
    """
    Compare normalized fields from Document A and Document B against schema rules.
    When auto_correct_from_reference is enabled, OCR typos/fuzzy matches (or missing
    values) in Document B are automatically corrected using Document A's trusted value.
    """
    schema_fields: list[dict[str, Any]] = schema.get("fields", [])

    errors_a_by_field: dict[str, list[dict[str, Any]]] = {}
    errors_b_by_field: dict[str, list[dict[str, Any]]] = {}
    for err in doc_a_validation.get("errors", []):
        errors_a_by_field.setdefault(err["field_name"], []).append(err)
    for err in doc_b_validation.get("errors", []):
        errors_b_by_field.setdefault(err["field_name"], []).append(err)

    rows: list[dict[str, Any]] = []
    matched_count = 0
    mismatched_count = 0
    missing_a_count = 0
    missing_b_count = 0
    missing_both_count = 0
    invalid_count = 0
    review_required_count = 0
    applicable_fields = 0

    for field_def in schema_fields:
        fname = field_def["name"]
        label = field_def.get("label", fname)
        ftype = field_def.get("type", "text")
        required = bool(field_def.get("required", False))
        allow_fuzzy = bool(field_def.get("fuzzy", False)) and ftype == "text"

        meta_a = doc_a_meta.get(fname, {})
        meta_b = doc_b_meta.get(fname, {})
        ext_a = doc_a_extracted.get(fname, {})
        ext_b = doc_b_extracted.get(fname, {})

        present_a = bool(meta_a.get("present"))
        present_b = bool(meta_b.get("present"))
        norm_a = doc_a_normalized.get(fname)
        norm_b = doc_b_normalized.get(fname)

        raw_a = meta_a.get("original") if meta_a.get("inferred") else ext_a.get("raw_value")
        raw_b = meta_b.get("original") if meta_b.get("inferred") else ext_b.get("raw_value")

        f_errs_a = [e for e in errors_a_by_field.get(fname, []) if e["error_type"] != "MISSING_MANDATORY_FIELD"]
        f_errs_b = [e for e in errors_b_by_field.get(fname, []) if e["error_type"] != "MISSING_MANDATORY_FIELD"]
        hard_errs_a = [e for e in f_errs_a if e["severity"] == "error"]
        hard_errs_b = [e for e in f_errs_b if e["severity"] == "error"]

        ambiguous = bool(meta_a.get("ambiguous") or meta_b.get("ambiguous"))
        low_conf = bool(ext_a.get("low_confidence") or ext_b.get("low_confidence"))

        similarity_score: float | None = None
        note = ""
        status = "MATCH"
        auto_corrected = False

        if not present_a and not present_b:
            status = "MISSING_IN_BOTH"
            missing_both_count += 1
            if required:
                applicable_fields += 1
                note = "Mandatory field is missing in both documents (never counted as a match)."
            else:
                note = "Optional field is absent in both documents (excluded from match percentage)."
        elif hard_errs_a:
            status = "INVALID"
            invalid_count += 1
            applicable_fields += 1
            reasons = [e["error_description"] for e in hard_errs_a]
            note = " ".join(reasons)
        elif not present_a and present_b:
            status = "MISSING_IN_A"
            missing_a_count += 1
            applicable_fields += 1
            note = f"Field '{label}' is missing in Document A."
        elif present_a and not present_b:
            applicable_fields += 1
            if auto_correct_from_reference and norm_a not in (None, ""):
                # Auto-fill missing Document B field from trusted Document A reference
                norm_b = norm_a
                present_b = True
                auto_corrected = True
                status = "MATCH"
                matched_count += 1
                note = f"Auto-filled missing Document B value from Reference ('{raw_a or norm_a}')."
            else:
                status = "MISSING_IN_B"
                missing_b_count += 1
                note = f"Field '{label}' is missing in Document B."
        elif ambiguous and not auto_correct_from_reference:
            status = "REVIEW_REQUIRED"
            review_required_count += 1
            applicable_fields += 1
            note = "Ambiguous value detected; manual confirmation is required before matching."
        else:
            applicable_fields += 1
            is_exact_equal = False
            if ftype in ("currency_amount", "number") and isinstance(norm_a, (int, float)) and isinstance(norm_b, (int, float)):
                is_exact_equal = abs(norm_a - norm_b) < 1e-6
            else:
                is_exact_equal = norm_a == norm_b

            if is_exact_equal:
                if low_conf and not auto_correct_from_reference:
                    status = "REVIEW_REQUIRED"
                    review_required_count += 1
                    note = "Values match, but OCR confidence was low on one or more tokens."
                else:
                    status = "MATCH"
                    matched_count += 1
                    note = "Normalized values match exactly."
                if ftype == "text":
                    similarity_score = 100.0
            else:
                if norm_a is not None and norm_b is not None:
                    similarity_score = round(float(fuzz.token_sort_ratio(str(norm_a), str(norm_b))), 2)

                # Auto-correct Document B from Reference when fuzzy-similar (e.g., "ajau shrms" -> "ajay sharma")
                # or when Document B had an OCR/validation error while Document A is valid
                if auto_correct_from_reference and norm_a not in (None, "") and (
                    (similarity_score is not None and similarity_score >= 60.0) or bool(hard_errs_b)
                ):
                    previous_b = raw_b or norm_b
                    norm_b = norm_a
                    f_errs_b = []
                    auto_corrected = True
                    status = "MATCH"
                    matched_count += 1
                    note = (
                        f"Auto-corrected Document B from '{previous_b}' to '{raw_a or norm_a}' "
                        f"using Reference (similarity: {similarity_score:.1f}%)."
                    )
                elif allow_fuzzy and similarity_score is not None and similarity_score >= fuzzy_threshold:
                    status = "REVIEW_REQUIRED"
                    review_required_count += 1
                    note = (
                        f"Approximate text match ({similarity_score:.1f}% similarity, threshold "
                        f"{fuzzy_threshold:.0f}%). Requires manual review rather than auto-verification."
                    )
                else:
                    status = "MISMATCH"
                    mismatched_count += 1
                    note = "Normalized values differ."

        doc_b_display_val = (
            _format_display_value(norm_b, ftype)
            if auto_corrected
            else (
                _format_display_value(norm_b if present_b and not ambiguous and not hard_errs_b else raw_b, ftype)
                if present_b
                else "Missing"
            )
        )

        rows.append(
            {
                "field_name": fname,
                "label": label,
                "field_type": ftype,
                "required": required,
                "document_a_raw": raw_a,
                "document_b_raw": raw_b,
                "document_a_normalized": norm_a,
                "document_b_normalized": norm_b,
                "document_a_display": _format_display_value(norm_a if present_a and not ambiguous and not hard_errs_a else raw_a, ftype) if present_a else "Missing",
                "document_b_display": doc_b_display_val,
                "document_a_source_label": ext_a.get("source_label"),
                "document_b_source_label": ext_b.get("source_label"),
                "status": status,
                "similarity_score": similarity_score,
                "low_confidence": low_conf,
                "auto_corrected": auto_corrected,
                "validation_errors": f_errs_a + f_errs_b,
                "note": note,
            }
        )

    missing_total = missing_a_count + missing_b_count + missing_both_count

    if applicable_fields == 0:
        match_percentage: float | None = None
    else:
        match_percentage = round((matched_count / applicable_fields) * 100.0, 2)

    reasons: list[str] = []
    has_manual_review_triggers = (
        invalid_count > 0
        or missing_a_count > 0
        or missing_b_count > 0
        or review_required_count > 0
        or any(r["required"] and r["status"] == "MISSING_IN_BOTH" for r in rows)
        or not doc_a_validation.get("is_valid", True)
    )

    if has_manual_review_triggers:
        overall_status = "MANUAL REVIEW REQUIRED"
        if invalid_count > 0:
            reasons.append(f"{invalid_count} field(s) failed schema validation.")
        if missing_a_count > 0:
            reasons.append(f"{missing_a_count} field(s) missing in Document A.")
        if missing_b_count > 0:
            reasons.append(f"{missing_b_count} field(s) missing in Document B.")
        req_missing_both = sum(1 for r in rows if r["required"] and r["status"] == "MISSING_IN_BOTH")
        if req_missing_both > 0:
            reasons.append(f"{req_missing_both} mandatory field(s) missing in both documents.")
        if review_required_count > 0:
            reasons.append(f"{review_required_count} field(s) flagged as ambiguous, low-confidence, or fuzzy matches requiring human review.")
        if mismatched_count > 0:
            reasons.append(f"{mismatched_count} field(s) also have conflicting values between Document A and Document B.")
    elif mismatched_count > 0:
        overall_status = "DISCREPANCIES FOUND"
        reasons.append(f"{mismatched_count} field(s) have differing values between Document A and Document B.")
    elif applicable_fields == 0:
        overall_status = "MANUAL REVIEW REQUIRED"
        reasons.append("No applicable fields could be verified from the uploaded documents.")
    else:
        overall_status = "VERIFIED"
        corrected_count = sum(1 for r in rows if r.get("auto_corrected"))
        if corrected_count > 0:
            reasons.append(
                f"All applicable fields verified ({corrected_count} field(s) in Document B auto-corrected from Reference)."
            )
        else:
            reasons.append("All applicable fields passed schema validation and matched after normalization.")

    return {
        "rows": rows,
        "summary": {
            "total_fields_checked": applicable_fields,
            "total_schema_fields": len(schema_fields),
            "matched_fields": matched_count,
            "mismatched_fields": mismatched_count,
            "missing_fields": missing_total,
            "missing_in_a": missing_a_count,
            "missing_in_b": missing_b_count,
            "missing_in_both": missing_both_count,
            "invalid_fields": invalid_count,
            "review_required_fields": review_required_count,
            "match_percentage": match_percentage,
            "fuzzy_threshold": fuzzy_threshold,
            "overall_status": overall_status,
            "overall_reasons": reasons,
        },
    }