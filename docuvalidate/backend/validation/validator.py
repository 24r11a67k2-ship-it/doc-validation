import re
from datetime import date as dt_date
from typing import Any

from django.conf import settings

from normalization.normalizer import normalize_whitespace

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ALLOWED_RULE_TYPES = {
    "date_not_future",
    "numeric_range",
    "min_length",
    "max_length",
    "allowed_values",
    "pattern",
    "date_gte_field",
}


def _err(
    field: str,
    original_value: Any,
    error_type: str,
    message: str,
    expected_format: str,
    severity: str = "ERROR",
) -> dict[str, Any]:
    return {
        "field": field,
        "original_value": original_value,
        "error_type": error_type,
        "message": message,
        "severity": severity,
        "expected_format": expected_format,
    }


def validate_document(
    schema: dict[str, Any],
    extracted_fields: dict[str, dict[str, Any]],
    normalized_values: dict[str, Any],
    normalization_meta: dict[str, dict[str, Any]],
    existing_identifiers: dict[str, set[str]] | None = None,
    reference_today: dt_date | None = None,
) -> dict[str, Any]:
    """
    Reusable, schema-driven validation engine using declarative allowlisted rules only.
    Never executes arbitrary user code. Never marks documents VALIDATED with blocking errors.
    """
    today = reference_today or dt_date.today()
    fields_def: dict[str, dict[str, Any]] = schema.get("fields", {})
    rules: list[dict[str, Any]] = schema.get("business_rules", [])
    dup_lookup = existing_identifiers or {}

    errors: list[dict[str, Any]] = []
    field_results: list[dict[str, Any]] = []

    valid_count = 0
    invalid_count = 0
    missing_count = 0
    review_count = 0

    for fname, fdef in fields_def.items():
        label = fdef.get("label") or fname.replace("_", " ").title()
        ftype = fdef.get("type", "string")
        required = bool(fdef.get("required", False))
        expected_fmt = fdef.get("expected_format") or ftype

        entry = extracted_fields.get(fname)
        meta = normalization_meta.get(fname, {})
        raw_val = entry.get("raw_value") if entry else None
        norm_val = normalized_values.get(fname)
        present = bool(meta.get("present")) and raw_val is not None and normalize_whitespace(raw_val) != ""

        field_errors: list[dict[str, Any]] = []
        field_status = "VALID"

        # 1. Missing / empty check
        if not present:
            if required:
                err = _err(
                    field=fname,
                    original_value=raw_val,
                    error_type="MISSING_MANDATORY_FIELD",
                    message=f"Mandatory field '{label}' is missing or empty.",
                    expected_format=expected_fmt,
                    severity="ERROR",
                )
                field_errors.append(err)
                errors.append(err)
                field_status = "MISSING"
                missing_count += 1
            else:
                field_status = "OPTIONAL_MISSING"
            field_results.append({
                "field": fname,
                "label": label,
                "type": ftype,
                "required": required,
                "extracted_value": None,
                "normalized_value": None,
                "status": field_status,
                "errors": field_errors,
                "source_label": entry.get("source_label") if entry else None,
            })
            continue

        # 2. Conflicting duplicate key extraction
        if entry and entry.get("conflicting"):
            err = _err(
                field=fname,
                original_value=raw_val,
                error_type="CONFLICTING_VALUES",
                message=f"Conflicting values extracted for '{label}': {raw_val} vs {entry.get('alternate_values')}.",
                expected_format="Single unambiguous value",
                severity="WARNING",
            )
            field_errors.append(err)
            errors.append(err)

        # 3. Low-confidence OCR flag
        if entry and entry.get("low_confidence"):
            err = _err(
                field=fname,
                original_value=raw_val,
                error_type="LOW_OCR_CONFIDENCE",
                message=f"Low OCR confidence detected on '{label}'. Manual verification recommended.",
                expected_format=expected_fmt,
                severity="WARNING",
            )
            field_errors.append(err)
            errors.append(err)

        # 4. Ambiguous date flag
        if meta.get("ambiguous"):
            err = _err(
                field=fname,
                original_value=raw_val,
                error_type="AMBIGUOUS_DATE",
                message=f"Date '{raw_val}' is ambiguous (DD/MM/YYYY vs MM/DD/YYYY). Please confirm manually.",
                expected_format="YYYY-MM-DD",
                severity="WARNING",
            )
            field_errors.append(err)
            errors.append(err)

        # 5. Parse error from normalizer
        elif meta.get("parse_error"):
            err_type = "INVALID_DATE" if ftype == "date" else f"INVALID_{ftype.upper()}"
            err = _err(
                field=fname,
                original_value=raw_val,
                error_type=err_type,
                message=meta["parse_error"],
                expected_format=expected_fmt,
                severity="ERROR",
            )
            field_errors.append(err)
            errors.append(err)

        # 6. Type-specific & constraint validations
        else:
            if ftype == "email":
                if not norm_val or not _EMAIL_RE.fullmatch(str(norm_val)):
                    err = _err(
                        field=fname,
                        original_value=raw_val,
                        error_type="INVALID_EMAIL",
                        message="Email address is not in a valid format.",
                        expected_format="name@example.com",
                        severity="ERROR",
                    )
                    field_errors.append(err)
                    errors.append(err)

            elif ftype == "phone_number":
                local_digits = meta.get("local_digits") or re.sub(r"\D", "", str(norm_val or ""))
                pattern = fdef.get("pattern") or getattr(settings, "DEFAULT_MOBILE_PATTERN", r"^[6-9][0-9]{9}$")
                if not pattern:
                    pattern = r"^[0-9]{7,15}$"
                if not re.fullmatch(pattern, local_digits):
                    err = _err(
                        field=fname,
                        original_value=raw_val,
                        error_type="INVALID_PHONE_NUMBER",
                        message=f"Phone number '{raw_val}' does not match the configured pattern.",
                        expected_format=expected_fmt or f"Regex: {pattern}",
                        severity="ERROR",
                    )
                    field_errors.append(err)
                    errors.append(err)

            elif ftype == "date":
                if not norm_val or not _ISO_DATE_RE.fullmatch(str(norm_val)):
                    err = _err(
                        field=fname,
                        original_value=raw_val,
                        error_type="INVALID_DATE",
                        message=f"'{raw_val}' is not a valid date.",
                        expected_format="YYYY-MM-DD",
                        severity="ERROR",
                    )
                    field_errors.append(err)
                    errors.append(err)
                elif fdef.get("disallow_future"):
                    parsed_d = dt_date.fromisoformat(str(norm_val))
                    if parsed_d > today:
                        err = _err(
                            field=fname,
                            original_value=raw_val,
                            error_type="FUTURE_DATE",
                            message=f"Date '{norm_val}' cannot be in the future.",
                            expected_format=f"Date on or before {today.isoformat()}",
                            severity="ERROR",
                        )
                        field_errors.append(err)
                        errors.append(err)

            elif ftype in ("integer", "decimal"):
                if not isinstance(norm_val, (int, float)):
                    err = _err(
                        field=fname,
                        original_value=raw_val,
                        error_type="INVALID_TYPE",
                        message=f"Expected {ftype} value for '{label}', got '{raw_val}'.",
                        expected_format=expected_fmt,
                        severity="ERROR",
                    )
                    field_errors.append(err)
                    errors.append(err)
                else:
                    min_v = fdef.get("minimum")
                    max_v = fdef.get("maximum")
                    if min_v is not None and norm_val < float(min_v):
                        err = _err(
                            field=fname,
                            original_value=raw_val,
                            error_type="OUT_OF_RANGE",
                            message=f"{label} ({norm_val}) is below minimum allowed value ({min_v}).",
                            expected_format=f">= {min_v}",
                            severity="ERROR",
                        )
                        field_errors.append(err)
                        errors.append(err)
                    if max_v is not None and norm_val > float(max_v):
                        err = _err(
                            field=fname,
                            original_value=raw_val,
                            error_type="OUT_OF_RANGE",
                            message=f"{label} ({norm_val}) exceeds maximum allowed value ({max_v}).",
                            expected_format=f"<= {max_v}",
                            severity="ERROR",
                        )
                        field_errors.append(err)
                        errors.append(err)

            elif ftype == "string":
                s_val = str(norm_val or "")
                min_len = fdef.get("min_length")
                max_len = fdef.get("max_length")
                if min_len is not None and len(s_val) < int(min_len):
                    err = _err(fname, raw_val, "MIN_LENGTH", f"{label} must be at least {min_len} characters.", f">= {min_len} chars")
                    field_errors.append(err)
                    errors.append(err)
                if max_len is not None and len(s_val) > int(max_len):
                    err = _err(fname, raw_val, "MAX_LENGTH", f"{label} must be at most {max_len} characters.", f"<= {max_len} chars")
                    field_errors.append(err)
                    errors.append(err)
                pat = fdef.get("pattern")
                if pat and not re.fullmatch(pat, s_val):
                    err = _err(fname, raw_val, "PATTERN_MISMATCH", f"{label} '{raw_val}' does not match required pattern.", expected_fmt)
                    field_errors.append(err)
                    errors.append(err)

            # Allowed values check
            allowed = fdef.get("allowed_values")
            if allowed and norm_val is not None:
                allowed_norm = {str(a).strip().lower() for a in allowed}
                if str(norm_val).strip().lower() not in allowed_norm:
                    err = _err(fname, raw_val, "INVALID_VALUE", f"'{raw_val}' is not in allowed values.", ", ".join(map(str, allowed)))
                    field_errors.append(err)
                    errors.append(err)

            # Duplicate identifier check (configurable scope passed in existing_identifiers)
            if fdef.get("unique_identifier") and norm_val is not None:
                seen = dup_lookup.get(fname, set())
                if str(norm_val).strip().lower() in seen:
                    err = _err(
                        field=fname,
                        original_value=raw_val,
                        error_type="DUPLICATE_IDENTIFIER",
                        message=f"Duplicate {label} '{norm_val}' already exists within the configured scope.",
                        expected_format="Unique value",
                        severity="ERROR",
                    )
                    field_errors.append(err)
                    errors.append(err)

        # Evaluate declarative allowlisted business rules targeting this field
        for rule in rules:
            rtype = rule.get("type")
            if rtype not in ALLOWED_RULE_TYPES or rule.get("field") != fname:
                continue
            sev = str(rule.get("severity") or "ERROR").upper()
            desc = rule.get("description") or "Business rule violation."
            already_types = {e["error_type"] for e in field_errors}

            if rtype == "date_not_future" and ftype == "date" and norm_val and _ISO_DATE_RE.fullmatch(str(norm_val)):
                if dt_date.fromisoformat(str(norm_val)) > today and "FUTURE_DATE" not in already_types:
                    err = _err(fname, raw_val, "FUTURE_DATE", desc, f"<= {today.isoformat()}", sev)
                    field_errors.append(err)
                    errors.append(err)
            elif rtype == "numeric_range" and isinstance(norm_val, (int, float)) and "OUT_OF_RANGE" not in already_types:
                lo, hi = rule.get("minimum"), rule.get("maximum")
                if (lo is not None and norm_val < float(lo)) or (hi is not None and norm_val > float(hi)):
                    err = _err(fname, raw_val, "OUT_OF_RANGE", desc, f"{lo}–{hi}", sev)
                    field_errors.append(err)
                    errors.append(err)

        # Determine final field status
        has_blocking = any(e["severity"] == "ERROR" for e in field_errors)
        has_warning = any(e["severity"] == "WARNING" for e in field_errors)
        if has_blocking:
            field_status = "INVALID"
            invalid_count += 1
        elif has_warning:
            field_status = "REVIEW"
            review_count += 1
        else:
            field_status = "VALID"
            valid_count += 1

        field_results.append({
            "field": fname,
            "label": label,
            "type": ftype,
            "required": required,
            "extracted_value": raw_val,
            "normalized_value": norm_val,
            "status": field_status,
            "errors": field_errors,
            "source_label": entry.get("source_label") if entry else None,
        })

    blocking_count = sum(1 for e in errors if e["severity"] == "ERROR")
    warning_count = sum(1 for e in errors if e["severity"] == "WARNING")
    applicable_fields = valid_count + invalid_count + missing_count + review_count

    if blocking_count > 0 or warning_count > 0:
        status = "NEEDS_REVIEW"
    else:
        status = "VALIDATED"

    return {
        "status": status,
        "total_applicable_fields": applicable_fields,
        "valid_fields": valid_count,
        "invalid_fields": invalid_count,
        "missing_fields": missing_count,
        "review_fields": review_count,
        "blocking_error_count": blocking_count,
        "warning_count": warning_count,
        "errors": errors,
        "field_results": field_results,
    }
