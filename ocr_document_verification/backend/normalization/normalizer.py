import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

CURRENCY_SYMBOL_MAP: dict[str, str] = {
    "₹": "INR",
    "rs.": "INR",
    "rs": "INR",
    "inr": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "¥": "JPY",
    "jpy": "JPY",
    "c$": "CAD",
    "cad": "CAD",
    "a$": "AUD",
    "aud": "AUD",
    "aed": "AED",
    "sgd": "SGD",
    "chf": "CHF",
}

ALLOWED_CURRENCIES = {"INR", "USD", "EUR", "GBP", "JPY", "CAD", "AUD", "AED", "SGD", "CHF"}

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
    cleaned = normalize_whitespace(name).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")
    return cleaned


def normalize_text(value: Any) -> str:
    return normalize_whitespace(value).lower()


def normalize_identifier(value: Any) -> str:
    return normalize_whitespace(value).upper()


def normalize_email(value: Any) -> str:
    return normalize_whitespace(value).lower()


def normalize_phone(value: Any) -> str:
    raw = normalize_whitespace(value)
    if not raw:
        return ""
    leading_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    return f"+{digits}" if leading_plus else digits


def parse_currency(raw_value: Any) -> str | None:
    raw = normalize_whitespace(raw_value)
    if not raw:
        return None
    lower = raw.lower()
    # Exact symbol/code match first
    if lower in CURRENCY_SYMBOL_MAP:
        return CURRENCY_SYMBOL_MAP[lower]
    upper = raw.upper()
    if upper in ALLOWED_CURRENCIES:
        return upper
    # Check symbols embedded in text
    for sym in ("₹", "$", "€", "£", "¥"):
        if sym in raw:
            return CURRENCY_SYMBOL_MAP[sym]
    # Check word token codes
    for token in re.findall(r"[A-Za-z]+\.?", raw):
        t_low = token.lower()
        if t_low in CURRENCY_SYMBOL_MAP:
            return CURRENCY_SYMBOL_MAP[t_low]
        if token.upper() in ALLOWED_CURRENCIES:
            return token.upper()
    return upper if re.fullmatch(r"[A-Z]{3}", upper) else None


def parse_monetary_amount(raw_value: Any) -> dict[str, Any]:
    raw = normalize_whitespace(raw_value)
    if not raw:
        return {"amount": None, "currency": None, "invalid": True, "error": "Empty monetary value."}

    currency = parse_currency(raw)
    # Remove known currency symbols & words while preserving sign, digits, commas, dots
    cleaned = raw
    for sym in ("₹", "$", "€", "£", "¥"):
        cleaned = cleaned.replace(sym, " ")
    cleaned = re.sub(
        r"\b(?:INR|USD|EUR|GBP|JPY|CAD|AUD|AED|SGD|CHF|RS\.?|RUPEES?|US\$|C\$|A\$)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = normalize_whitespace(cleaned).replace(" ", "")

    # Support accounting parentheses negative notation: (1,500.00)
    is_neg = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        is_neg = True
        cleaned = cleaned[1:-1]

    if cleaned.startswith("-"):
        is_neg = True
        cleaned = cleaned[1:]
    elif cleaned.startswith("+"):
        cleaned = cleaned[1:]

    if not re.fullmatch(r"[\d.,]+", cleaned):
        return {
            "amount": None,
            "currency": currency,
            "invalid": True,
            "error": f"Cannot parse monetary amount from '{raw}'.",
        }

    # Handle thousand/decimal separators carefully
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            # European format 1.500,00
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            # Standard format 1,500.00
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) == 2:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")

    try:
        dec = Decimal(cleaned).quantize(Decimal("0.01"))
        if is_neg:
            dec = -dec
        return {
            "amount": float(dec),
            "amount_str": f"{dec:.2f}",
            "currency": currency,
            "invalid": False,
            "error": None,
        }
    except (InvalidOperation, ValueError):
        return {
            "amount": None,
            "currency": currency,
            "invalid": True,
            "error": f"Invalid decimal amount '{raw}'.",
        }


def parse_date(raw_value: Any) -> dict[str, Any]:
    """
    Parse unambiguous dates to YYYY-MM-DD.
    Flag ambiguous dates (e.g., 03/04/2026) instead of guessing!
    """
    raw = normalize_whitespace(raw_value)
    if not raw:
        return {"normalized": None, "ambiguous": False, "invalid": True, "reason": "Empty date value."}

    # 1. ISO format YYYY-MM-DD / YYYY/MM/DD / YYYY.MM.DD
    iso_match = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", raw)
    if iso_match:
        y, m, d = map(int, iso_match.groups())
        try:
            dt = datetime(y, m, d)
            return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
        except ValueError:
            return {
                "normalized": None,
                "ambiguous": False,
                "invalid": True,
                "reason": f"'{raw}' is not a valid calendar date.",
            }

    # 2. Named month formats (unambiguous)
    cleaned_alpha = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", raw, flags=re.IGNORECASE)
    for fmt in _MONTH_FORMATS:
        try:
            dt = datetime.strptime(cleaned_alpha, fmt)
            return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
        except ValueError:
            continue

    # 3. Numeric DD/MM/YYYY or MM/DD/YYYY
    num_match = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", raw)
    if num_match:
        p1, p2, year = map(int, num_match.groups())
        if p1 > 12 and 1 <= p2 <= 12:
            # Clearly DD/MM/YYYY (e.g., 22/12/2026)
            try:
                dt = datetime(year, p2, p1)
                return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
            except ValueError:
                return {
                    "normalized": None,
                    "ambiguous": False,
                    "invalid": True,
                    "reason": f"'{raw}' is not a valid calendar date.",
                }
        if p2 > 12 and 1 <= p1 <= 12:
            # Clearly MM/DD/YYYY (e.g., 12/22/2026)
            try:
                dt = datetime(year, p1, p2)
                return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
            except ValueError:
                return {
                    "normalized": None,
                    "ambiguous": False,
                    "invalid": True,
                    "reason": f"'{raw}' is not a valid calendar date.",
                }
        if 1 <= p1 <= 12 and 1 <= p2 <= 12:
            if p1 == p2:
                # e.g., 05/05/2026 is unambiguous!
                try:
                    dt = datetime(year, p1, p2)
                    return {"normalized": dt.strftime("%Y-%m-%d"), "ambiguous": False, "invalid": False, "reason": None}
                except ValueError:
                    return {
                        "normalized": None,
                        "ambiguous": False,
                        "invalid": True,
                        "reason": f"'{raw}' is not a valid calendar date.",
                    }
            # Ambiguous day/month order — do NOT guess!
            return {
                "normalized": None,
                "ambiguous": True,
                "invalid": False,
                "reason": (
                    f"Date '{raw}' is ambiguous (could be DD/MM/YYYY or MM/DD/YYYY). "
                    "Manual review is required."
                ),
            }
        return {
            "normalized": None,
            "ambiguous": False,
            "invalid": True,
            "reason": f"'{raw}' has out-of-range month or day values.",
        }

    return {
        "normalized": None,
        "ambiguous": False,
        "invalid": True,
        "reason": f"Unrecognized date format: '{raw}'.",
    }


def normalize_field_value(field_def: dict[str, Any], raw_value: Any) -> dict[str, Any]:
    field_type = field_def.get("type", "text")
    raw_str = normalize_whitespace(raw_value)
    if not raw_str:
        return {
            "original": raw_value,
            "normalized": None,
            "ambiguous": False,
            "parse_error": None,
            "inferred_currency": None,
        }

    if field_type == "identifier":
        return {
            "original": raw_value,
            "normalized": normalize_identifier(raw_str),
            "ambiguous": False,
            "parse_error": None,
            "inferred_currency": None,
        }
    if field_type == "email":
        return {
            "original": raw_value,
            "normalized": normalize_email(raw_str),
            "ambiguous": False,
            "parse_error": None,
            "inferred_currency": None,
        }
    if field_type == "phone":
        return {
            "original": raw_value,
            "normalized": normalize_phone(raw_str),
            "ambiguous": False,
            "parse_error": None,
            "inferred_currency": None,
        }
    if field_type == "date":
        parsed = parse_date(raw_str)
        return {
            "original": raw_value,
            "normalized": parsed["normalized"],
            "ambiguous": parsed["ambiguous"],
            "parse_error": parsed["reason"] if parsed["invalid"] else None,
            "inferred_currency": None,
        }
    if field_type == "currency":
        code = parse_currency(raw_str)
        return {
            "original": raw_value,
            "normalized": code,
            "ambiguous": False,
            "parse_error": None if code else f"Unrecognized currency '{raw_str}'.",
            "inferred_currency": None,
        }
    if field_type in ("currency_amount", "number"):
        parsed = parse_monetary_amount(raw_str)
        return {
            "original": raw_value,
            "normalized": parsed["amount"],
            "ambiguous": False,
            "parse_error": parsed["error"] if parsed["invalid"] else None,
            "inferred_currency": parsed["currency"],
        }
    # Default: text
    return {
        "original": raw_value,
        "normalized": normalize_text(raw_str),
        "ambiguous": False,
        "parse_error": None,
        "inferred_currency": None,
    }


def normalize_document_fields(
    schema_fields: list[dict[str, Any]],
    extracted_fields: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """
    Normalize all extracted fields according to schema definitions.
    Returns (normalized_values_map, normalization_meta_map).
    """
    normalized_values: dict[str, Any] = {}
    meta: dict[str, dict[str, Any]] = {}
    inferred_currencies: list[str] = []

    for field_def in schema_fields:
        fname = field_def["name"]
        entry = extracted_fields.get(fname)
        if not entry or entry.get("raw_value") is None or normalize_whitespace(entry.get("raw_value")) == "":
            normalized_values[fname] = None
            meta[fname] = {
                "original": entry.get("raw_value") if entry else None,
                "normalized": None,
                "ambiguous": False,
                "parse_error": None,
                "inferred_currency": None,
                "present": False,
            }
            continue

        result = normalize_field_value(field_def, entry["raw_value"])
        normalized_values[fname] = result["normalized"]
        meta[fname] = {**result, "present": True}
        if result["inferred_currency"]:
            inferred_currencies.append(result["inferred_currency"])

    # If schema defines a currency field and it wasn't explicitly extracted,
    # infer ISO currency code from extracted monetary fields (without hiding provenance)
    has_currency_field = any(f["name"] == "currency" for f in schema_fields)
    if has_currency_field and not normalized_values.get("currency") and inferred_currencies:
        unique_currencies = list(dict.fromkeys(inferred_currencies))
        if len(unique_currencies) == 1:
            normalized_values["currency"] = unique_currencies[0]
            meta["currency"] = {
                "original": f"(inferred from amount symbol: {unique_currencies[0]})",
                "normalized": unique_currencies[0],
                "ambiguous": False,
                "parse_error": None,
                "inferred_currency": unique_currencies[0],
                "inferred": True,
                "present": True,
            }
        else:
            meta["currency"] = {
                "original": f"(conflicting currency indicators: {', '.join(unique_currencies)})",
                "normalized": None,
                "ambiguous": True,
                "parse_error": None,
                "inferred_currency": None,
                "present": True,
            }

    return normalized_values, meta
