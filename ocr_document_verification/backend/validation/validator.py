import re
from typing import Any

from normalization.normalizer import ALLOWED_CURRENCIES, normalize_whitespace

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _make_error(
    document: str,
    field_name: str,
    original_value: Any,
    error_type: str,
    description: str,
    expected_format: str,
    severity: str = "error",
) -> dict[str, Any]:
    return {
        "document": document,
        "field_name": field_name,
        "original_value": original_value,
        "error_type": error_type,
        "error_description": description,
        "expected_format": expected_format,
        "severity": severity,
    }


def validate_document(
    document_label: str,
    schema: dict[str, Any],
    extracted_fields: dict[str, dict[str, Any]],
    normalized_values: dict[str, Any],
    normalization_meta: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """
    Validate a single document (A or B) independently against schema rules.
    Never silently corrects invalid values.
    """
    errors: list[dict[str, Any]] = []
    schema_fields: list[dict[str, Any]] = schema.get("fields", [])
    business_rules: list[dict[str, Any]] = schema.get("business_rules", [])

    for field_def in schema_fields:
        fname = field_def["name"]
        label = field_def.get("label", fname)
        ftype = field_def.get("type", "text")
        required = bool(field_def.get("required", False))
        expected_fmt = field_def.get("expected_format", ftype)

        raw_entry = extracted_fields.get(fname)
        meta = normalization_meta.get(fname, {})
        raw_val = meta.get("original") if meta.get("inferred") else (raw_entry.get("raw_value") if raw_entry else None)
        norm_val = normalized_values.get(fname)
        is_present = bool(meta.get("present")) or (raw_val is not None and normalize_whitespace(raw_val) != "")

        # 1. Mandatory / missing checks
        if not is_present:
            if required:
                errors.append(
                    _make_error(
                        document=document_label,
                        field_name=fname,
                        original_value=raw_val,
                        error_type="MISSING_MANDATORY_FIELD",
                        description=f"Mandatory field '{label}' is missing in Document {document_label}.",
                        expected_format=expected_fmt,
                        severity="error",
                    )
                )
            continue

        # 2. Ambiguous value check (e.g., 03/04/2026)
        if meta.get("ambiguous"):
            errors.append(
                _make_error(
                    document=document_label,
                    field_name=fname,
                    original_value=raw_val,
                    error_type="AMBIGUOUS_VALUE",
                    description=meta.get("parse_error") or f"Value '{raw_val}' for '{label}' is ambiguous and requires manual review.",
                    expected_format=expected_fmt,
                    severity="warning",
                )
            )
            continue

        # 3. Parse error during normalization
        if meta.get("parse_error"):
            err_type = "INVALID_DATE" if ftype == "date" else "INVALID_FORMAT"
            errors.append(
                _make_error(
                    document=document_label,
                    field_name=fname,
                    original_value=raw_val,
                    error_type=err_type,
                    description=meta["parse_error"],
                    expected_format=expected_fmt,
                    severity="error",
                )
            )
            continue

        # 4. Type-specific validation
        if ftype == "email":
            if not norm_val or not _EMAIL_RE.fullmatch(str(norm_val)):
                errors.append(
                    _make_error(
                        document=document_label,
                        field_name=fname,
                        original_value=raw_val,
                        error_type="INVALID_EMAIL",
                        description=f"'{raw_val}' is not a valid email address.",
                        expected_format=expected_fmt,
                        severity="error",
                    )
                )

        elif ftype == "date":
            if not norm_val or not _ISO_DATE_RE.fullmatch(str(norm_val)):
                errors.append(
                    _make_error(
                        document=document_label,
                        field_name=fname,
                        original_value=raw_val,
                        error_type="INVALID_DATE",
                        description=f"'{raw_val}' could not be validated as a valid YYYY-MM-DD date.",
                        expected_format=expected_fmt,
                        severity="error",
                    )
                )

        elif ftype == "phone":
            digits = re.sub(r"\D", "", str(norm_val or ""))
            if len(digits) < 7 or len(digits) > 15:
                errors.append(
                    _make_error(
                        document=document_label,
                        field_name=fname,
                        original_value=raw_val,
                        error_type="INVALID_PHONE",
                        description=f"Phone number '{raw_val}' must contain between 7 and 15 digits.",
                        expected_format=expected_fmt,
                        severity="error",
                    )
                )

        elif ftype in ("currency_amount", "number"):
            if norm_val is None or not isinstance(norm_val, (int, float)):
                errors.append(
                    _make_error(
                        document=document_label,
                        field_name=fname,
                        original_value=raw_val,
                        error_type="INVALID_NUMBER",
                        description=f"'{raw_val}' is not a valid numeric value.",
                        expected_format=expected_fmt,
                        severity="error",
                    )
                )
            else:
                if ftype == "currency_amount" and norm_val < 0:
                    errors.append(
                        _make_error(
                            document=document_label,
                            field_name=fname,
                            original_value=raw_val,
                            error_type="NEGATIVE_MONETARY_VALUE",
                            description=f"Monetary field '{label}' cannot be negative ({raw_val}).",
                            expected_format=expected_fmt,
                            severity="error",
                        )
                    )
                min_val = field_def.get("min_value")
                max_val = field_def.get("max_value")
                if min_val is not None and norm_val < float(min_val) and not (ftype == "currency_amount" and norm_val < 0):
                    errors.append(
                        _make_error(
                            document=document_label,
                            field_name=fname,
                            original_value=raw_val,
                            error_type="OUT_OF_RANGE",
                            description=f"Value {norm_val} is below minimum allowed value ({min_val}).",
                            expected_format=f">= {min_val}",
                            severity="error",
                        )
                    )
                if max_val is not None and norm_val > float(max_val):
                    errors.append(
                        _make_error(
                            document=document_label,
                            field_name=fname,
                            original_value=raw_val,
                            error_type="OUT_OF_RANGE",
                            description=f"Value {norm_val} exceeds maximum allowed value ({max_val}).",
                            expected_format=f"<= {max_val}",
                            severity="error",
                        )
                    )

        elif ftype == "currency":
            allowed = set(field_def.get("allowed_values") or ALLOWED_CURRENCIES)
            if not norm_val or str(norm_val).upper() not in allowed:
                errors.append(
                    _make_error(
                        document=document_label,
                        field_name=fname,
                        original_value=raw_val,
                        error_type="INVALID_CURRENCY",
                        description=f"Currency '{raw_val}' is not in allowed ISO currency codes ({', '.join(sorted(allowed))}).",
                        expected_format=expected_fmt,
                        severity="error",
                    )
                )

    # 5. Domain-specific business rules
    for rule in business_rules:
        rtype = rule.get("type")
        severity = rule.get("severity", "error")
        desc = rule.get("description", "Business rule violation.")

        if rtype == "lte_field":
            a_name = rule.get("field")
            b_name = rule.get("other_field")
            a_val = normalized_values.get(a_name)
            b_val = normalized_values.get(b_name)
            if isinstance(a_val, (int, float)) and isinstance(b_val, (int, float)) and a_val > b_val:
                errors.append(
                    _make_error(
                        document=document_label,
                        field_name=a_name,
                        original_value=a_val,
                        error_type="BUSINESS_RULE_VIOLATION",
                        description=f"{desc} ({a_name}={a_val}, {b_name}={b_val})",
                        expected_format=f"{a_name} <= {b_name}",
                        severity=severity,
                    )
                )

        elif rtype == "sum_equals":
            parts = rule.get("fields", [])
            target = rule.get("target")
            tolerance = float(rule.get("tolerance", 0.05))
            vals = [normalized_values.get(p) for p in parts]
            target_val = normalized_values.get(target)
            if all(isinstance(v, (int, float)) for v in vals) and isinstance(target_val, (int, float)):
                total = sum(vals)
                if abs(total - target_val) > tolerance:
                    errors.append(
                        _make_error(
                            document=document_label,
                            field_name=target,
                            original_value=target_val,
                            error_type="BUSINESS_RULE_VIOLATION",
                            description=f"{desc} (sum={total:.2f}, {target}={target_val:.2f})",
                            expected_format=f"{' + '.join(parts)} ≈ {target}",
                            severity=severity,
                        )
                    )

        elif rtype == "date_gte_field":
            a_name = rule.get("field")
            b_name = rule.get("other_field")
            a_val = normalized_values.get(a_name)
            b_val = normalized_values.get(b_name)
            if a_val and b_val and _ISO_DATE_RE.fullmatch(str(a_val)) and _ISO_DATE_RE.fullmatch(str(b_val)):
                if str(a_val) < str(b_val):
                    errors.append(
                        _make_error(
                            document=document_label,
                            field_name=a_name,
                            original_value=a_val,
                            error_type="BUSINESS_RULE_VIOLATION",
                            description=f"{desc} ({a_name}={a_val}, {b_name}={b_val})",
                            expected_format=f"{a_name} >= {b_name}",
                            severity=severity,
                        )
                    )

    error_count = sum(1 for e in errors if e["severity"] == "error")
    warning_count = sum(1 for e in errors if e["severity"] == "warning")

    return {
        "document": document_label,
        "is_valid": error_count == 0,
        "error_count": error_count,
        "warning_count": warning_count,
        "errors": errors,
    }
