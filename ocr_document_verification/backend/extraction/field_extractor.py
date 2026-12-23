import re
from typing import Any

from normalization.normalizer import normalize_field_name, normalize_whitespace

# Match separators: colon, equals, pipe, tab, or 2+ spaces
_KV_SEPARATORS = (
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s*[:=]\s*(.*?)\s*$"),
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s*\|\s*(.*?)\s*$"),
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s*(?:\t+|\s{2,})\s*(.*?)\s*$"),
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s+[-–]\s+(.*?)\s*$"),
)


def _build_alias_lookup(schema_fields: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for field_def in schema_fields:
        canonical = field_def["name"]
        candidates = [canonical, field_def.get("label", "")] + list(field_def.get("aliases", []))
        for alias in candidates:
            key = normalize_field_name(alias)
            if key:
                lookup[key] = field_def
    return lookup


def _split_line_kv(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("---"):
        return None
    for pattern in _KV_SEPARATORS:
        match = pattern.match(stripped)
        if match:
            key, val = match.group(1).strip(), match.group(2).strip()
            if key and not key.isdigit():
                return key, val
    return None


def _check_low_confidence(value: str, low_confidence_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not value or not low_confidence_words:
        return []
    tokens = {t.lower().strip(".,:;()[]{}") for t in value.split() if t.strip()}
    matched: list[dict[str, Any]] = []
    for item in low_confidence_words:
        w = (item.get("text") or "").lower().strip(".,:;()[]{}")
        if w and w in tokens:
            matched.append(item)
    return matched


def extract_fields_from_text(
    raw_text: str,
    schema_fields: list[dict[str, Any]],
    low_confidence_words: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Extract schema key-value fields from raw document text using regular expressions,
    alias mappings, and multi-line fallback while preserving exact original values.
    Never invents missing values.
    """
    alias_lookup = _build_alias_lookup(schema_fields)
    low_conf_list = low_confidence_words or []

    extracted: dict[str, dict[str, Any]] = {}
    unmapped: list[dict[str, str]] = []
    lines = raw_text.splitlines()

    i = 0
    while i < len(lines):
        raw_line = lines[i].strip()
        if not raw_line:
            i += 1
            continue

        pair = _split_line_kv(raw_line)
        if pair is not None:
            raw_key, raw_val = pair
            norm_key = normalize_field_name(raw_key)

            # Support multi-line label with empty value right after colon (e.g., "Invoice No:\nINV-1001")
            if raw_val == "" and i + 1 < len(lines):
                next_line = lines[i + 1].strip()
                if next_line and _split_line_kv(next_line) is None and not next_line.startswith("---"):
                    raw_val = next_line
                    i += 1

            field_def = alias_lookup.get(norm_key)
            if field_def:
                fname = field_def["name"]
                if fname not in extracted:
                    low_hits = _check_low_confidence(raw_val, low_conf_list)
                    extracted[fname] = {
                        "field_name": fname,
                        "source_label": raw_key,
                        "raw_value": raw_val if raw_val != "" else None,
                        "line_number": i + 1,
                        "low_confidence": bool(low_hits),
                        "low_confidence_tokens": low_hits,
                    }
            elif raw_val != "":
                unmapped.append({"label": raw_key, "value": raw_val, "line_number": i + 1})
        else:
            # Multi-line standalone alias followed by value on next line
            norm_line = normalize_field_name(raw_line)
            field_def = alias_lookup.get(norm_line)
            if field_def and i + 1 < len(lines):
                next_line = lines[i + 1].strip()
                if next_line and _split_line_kv(next_line) is None and not next_line.startswith("---"):
                    fname = field_def["name"]
                    if fname not in extracted:
                        low_hits = _check_low_confidence(next_line, low_conf_list)
                        extracted[fname] = {
                            "field_name": fname,
                            "source_label": raw_line,
                            "raw_value": next_line,
                            "line_number": i + 1,
                            "low_confidence": bool(low_hits),
                            "low_confidence_tokens": low_hits,
                        }
                        i += 1
        i += 1

    # Fallback regex scan for common embedded labels inside prose lines (strictly grounded in text)
    for field_def in schema_fields:
        fname = field_def["name"]
        if fname in extracted:
            continue
        aliases = [field_def.get("label", ""), fname.replace("_", " ")] + list(field_def.get("aliases", []))
        aliases = sorted({a.strip() for a in aliases if a and a.strip()}, key=len, reverse=True)
        for alias in aliases:
            escaped = re.escape(alias).replace(r"\ ", r"\s+")
            pattern = re.compile(rf"\b{escaped}\b\s*[:#=-]\s*([^\n|;]+)", re.IGNORECASE)
            match = pattern.search(raw_text)
            if match:
                val = normalize_whitespace(match.group(1))
                if val:
                    low_hits = _check_low_confidence(val, low_conf_list)
                    extracted[fname] = {
                        "field_name": fname,
                        "source_label": alias,
                        "raw_value": val,
                        "line_number": None,
                        "low_confidence": bool(low_hits),
                        "low_confidence_tokens": low_hits,
                    }
                    break

    return {
        "fields": extracted,
        "unmapped_fields": unmapped,
    }
