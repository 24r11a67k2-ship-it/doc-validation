import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings

_MONTH_FORMATS = (
    "%d %b %Y",
    "%d-%b-%Y",
    "%d %B %Y",
    "%d-%B-%Y",
    "%b %d, %Y",
    "%b %d %Y",
    "%B %d, %Y",
    "%B %d %Y",
    "%Y %b %d",
    "%Y-%b-%d",
)


def normalize_whitespace(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_field_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", normalize_whitespace(name).lower()).strip("_")


def parse_date(raw_value: Any) -> dict[str, Any]:
    """
    Convert unambiguous dates to YYYY-MM-DD.
    Flag ambiguous numeric dates (e.g., 03/04/2026) instead of guessing.
    """
    raw = normalize_whitespace(raw_value)
    if not raw:
        return {"normalized": None, "ambiguous": False, "invalid": True, "reason": "Date value is empty."}

    iso = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", raw)
    if iso:
        y, m, d = map(int, iso.groups())
        try:
            dt = datetime(y, m, d)
            return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
        except ValueError:
            return {"normalized": None, "ambiguous": False, "invalid": True, "reason": f"'{raw}' is not a valid calendar date."}

    alpha = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", raw, flags=re.IGNORECASE)
    for fmt in _MONTH_FORMATS:
        try:
            dt = datetime.strptime(alpha, fmt)
            return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
        except ValueError:
            continue

    num = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", raw)
    if num:
        p1, p2, year = map(int, num.groups())
        if p1 > 12 and 1 <= p2 <= 12:
            try:
                dt = datetime(year, p2, p1)
                return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
            except ValueError:
                return {"normalized": None, "ambiguous": False, "invalid": True, "reason": f"'{raw}' is not a valid calendar date."}
        if p2 > 12 and 1 <= p1 <= 12:
            try:
                dt = datetime(year, p1, p2)
                return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
            except ValueError:
                return {"normalized": None, "ambiguous": False, "invalid": True, "reason": f"'{raw}' is not a valid calendar date."}
        if 1 <= p1 <= 12 and 1 <= p2 <= 12:
            if p1 == p2:
                try:
                    dt = datetime(year, p1, p2)
                    return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
                except ValueError:
                    return {"normalized": None, "ambiguous": False, "invalid": True, "reason": f"'{raw}' is not a valid calendar date."}
            return {
                "normalized": None,
                "ambiguous": True,
                "invalid": False,
                "reason": f"Date '{raw}' is ambiguous (DD/MM/YYYY vs MM/DD/YYYY). Manual review required.",
            }
        return {"normalized": None, "ambiguous": False, "invalid": True, "reason": f"'{raw}' has out-of-range day or month."}

    return {"normalized": None, "ambiguous": False, "invalid": True, "reason": f"Unrecognized date format: '{raw}'."}


def normalize_phone_number(raw_value: Any, country: str | None = None, country_code: str | None = None) -> dict[str, Any]:
    """
    Strip formatting spaces/hyphens/parens.
    Add +91 ONLY when the configured country is India (IN) and the local number is 10 digits.
    """
    raw = normalize_whitespace(raw_value)
    cfg_country = (country or getattr(settings, "DEFAULT_COUNTRY", "IN")).upper()
    cfg_code = (country_code or getattr(settings, "DEFAULT_COUNTRY_CODE", "+91")).strip()

    has_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return {"normalized": None, "local_digits": ""}

    local_digits = digits
    if has_plus and cfg_country == "IN" and digits.startswith("91") and len(digits) == 12:
        local_digits = digits[2:]
        return {"normalized": f"+{digits}", "local_digits": local_digits}
    if not has_plus and cfg_country == "IN" and len(digits) == 10:
        return {"normalized": f"{cfg_code}{digits}", "local_digits": digits}
    if not has_plus and cfg_country == "IN" and digits.startswith("91") and len(digits) == 12:
        return {"normalized": f"+{digits}", "local_digits": digits[2:]}
    if has_plus:
        return {"normalized": f"+{digits}", "local_digits": digits}
    return {"normalized": digits, "local_digits": digits}


def normalize_email(raw_value: Any) -> str:
    raw = normalize_whitespace(raw_value)
    if "@" in raw:
        local, domain = raw.rsplit("@", 1)
        return f"{local.strip()}@{domain.strip().lower()}"
    return raw.lower()


def normalize_document(
    schema_fields: dict[str, dict[str, Any]],
    extracted_fields: dict[str, dict[str, Any]],
    country: str | None = None,
    country_code: str | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """
    Normalize extracted fields into a canonical JSON dict without silently fixing invalid values.
    """
    normalized: dict[str, Any] = {}
    meta: dict[str, dict[str, Any]] = {}

    for fname, fdef in schema_fields.items():
        entry = extracted_fields.get(fname)
        raw_val = entry.get("raw_value") if entry else None
        raw_str = normalize_whitespace(raw_val)
        ftype = fdef.get("type", "string")

        if raw_val is None or raw_str == "":
            normalized[fname] = None
            meta[fname] = {"present": False, "original": raw_val, "ambiguous": False, "parse_error": None}
            continue

        if ftype == "date":
            res = parse_date(raw_str)
            normalized[fname] = res["normalized"]
            meta[fname] = {
                "present": True,
                "original": raw_val,
                "ambiguous": res["ambiguous"],
                "parse_error": res["reason"] if res["invalid"] else None,
            }
        elif ftype == "email":
            # Do NOT silently correct invalid email syntax — only normalize domain casing
            normalized[fname] = normalize_email(raw_str)
            meta[fname] = {"present": True, "original": raw_val, "ambiguous": False, "parse_error": None}
        elif ftype == "phone_number":
            res = normalize_phone_number(raw_str, country=country, country_code=country_code)
            normalized[fname] = res["normalized"]
            meta[fname] = {
                "present": True,
                "original": raw_val,
                "local_digits": res["local_digits"],
                "ambiguous": False,
                "parse_error": None,
            }
        elif ftype == "integer":
            cleaned = re.sub(r"\s*(?:years?|yrs?)\.?$", "", raw_str, flags=re.IGNORECASE).strip()
            try:
                if not re.fullmatch(r"-?\d+", cleaned):
                    raise ValueError(f"'{raw_str}' is not a valid integer.")
                normalized[fname] = int(cleaned)
                meta[fname] = {"present": True, "original": raw_val, "ambiguous": False, "parse_error": None}
            except ValueError as exc:
                normalized[fname] = None
                meta[fname] = {"present": True, "original": raw_val, "ambiguous": False, "parse_error": str(exc)}
        elif ftype == "decimal":
            cleaned = raw_str.rstrip("%").replace(",", "").strip()
            try:
                dec = Decimal(cleaned)
                normalized[fname] = int(dec) if dec % 1 == 0 else float(dec)
                meta[fname] = {"present": True, "original": raw_val, "ambiguous": False, "parse_error": None}
            except (InvalidOperation, ValueError):
                normalized[fname] = None
                meta[fname] = {
                    "present": True,
                    "original": raw_val,
                    "ambiguous": False,
                    "parse_error": f"'{raw_str}' is not a valid decimal number.",
                }
        elif ftype == "boolean":
            low = raw_str.lower()
            if low in ("true", "yes", "1", "y"):
                normalized[fname] = True
                meta[fname] = {"present": True, "original": raw_val, "ambiguous": False, "parse_error": None}
            elif low in ("false", "no", "0", "n"):
                normalized[fname] = False
                meta[fname] = {"present": True, "original": raw_val, "ambiguous": False, "parse_error": None}
            else:
                normalized[fname] = None
                meta[fname] = {
                    "present": True,
                    "original": raw_val,
                    "ambiguous": False,
                    "parse_error": f"'{raw_str}' is not a valid boolean.",
                }
        else:
            # Preserve identifiers/leading zeros; trim and collapse whitespace
            normalized[fname] = raw_str
            meta[fname] = {"present": True, "original": raw_val, "ambiguous": False, "parse_error": None}

    return normalized, meta
