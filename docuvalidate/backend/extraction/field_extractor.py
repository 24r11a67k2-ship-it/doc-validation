import re
from typing import Any

from normalization.normalizer import normalize_field_name, normalize_whitespace

_KV_SEPARATORS = (
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s*[:=]\s*(.*?)\s*$"),
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s*\|\s*(.*?)\s*$"),
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s*(?:\t+|\s{2,})\s*(.*?)\s*$"),
    re.compile(r"^\s*([A-Za-z][A-Za-z0-9\s./()#&-]{1,55}?)\s+[-–]\s+(.*?)\s*$"),
)


def _build_alias_lookup(fields_dict: dict[str, dict[str, Any]]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for canonical, fdef in fields_dict.items():
        candidates = [canonical, fdef.get("label", "")] + list(fdef.get("aliases", []))
        for alias in candidates:
            key = normalize_field_name(alias)
            if key:
                lookup[key] = canonical
    return lookup


def _split_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("---"):
        return None
    for pat in _KV_SEPARATORS:
        m = pat.match(stripped)
        if m:
            k, v = m.group(1).strip(), m.group(2).strip()
            if k and not k.isdigit():
                return k, v
    return None


def _low_conf_hits(value: str, low_conf_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not value or not low_conf_words:
        return []
    tokens = {t.lower().strip(".,:;()[]{}") for t in value.split() if t.strip()}
    return [w for w in low_conf_words if (w.get("text") or "").lower().strip(".,:;()[]{}") in tokens]


def extract_fields_from_text(
    raw_text: str,
    schema_fields: dict[str, dict[str, Any]],
    low_confidence_words: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Extract key-value pairs mapped to the schema's canonical field names.
    Flags conflicting duplicate keys and low-confidence OCR tokens for manual review.
    Never invents missing values.
    """
    lookup = _build_alias_lookup(schema_fields)
    low_conf = low_confidence_words or []
    extracted: dict[str, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    unmapped: list[dict[str, Any]] = []

    lines = raw_text.splitlines()
    i = 0
    while i < len(lines):
        raw_line = lines[i].strip()
        if not raw_line:
            i += 1
            continue

        pair = _split_line(raw_line)
        if pair is not None:
            raw_key, raw_val = pair
            if raw_val == "" and i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if nxt and _split_line(nxt) is None and not nxt.startswith("---"):
                    raw_val = nxt
                    i += 1
            canonical = lookup.get(normalize_field_name(raw_key))
            if canonical:
                hits = _low_conf_hits(raw_val, low_conf)
                if canonical in extracted:
                    prev_val = extracted[canonical].get("raw_value")
                    if normalize_whitespace(prev_val) != normalize_whitespace(raw_val) and raw_val:
                        extracted[canonical]["conflicting"] = True
                        extracted[canonical]["alternate_values"] = extracted[canonical].get("alternate_values", []) + [raw_val]
                        conflicts.append({"field": canonical, "first_value": prev_val, "conflicting_value": raw_val})
                else:
                    extracted[canonical] = {
                        "field": canonical,
                        "source_label": raw_key,
                        "raw_value": raw_val if raw_val != "" else None,
                        "line_number": i + 1,
                        "low_confidence": bool(hits),
                        "low_confidence_tokens": hits,
                        "conflicting": False,
                    }
            elif raw_val != "":
                unmapped.append({"label": raw_key, "value": raw_val, "line_number": i + 1})
        else:
            canonical = lookup.get(normalize_field_name(raw_line))
            if canonical and canonical not in extracted and i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if nxt and _split_line(nxt) is None and not nxt.startswith("---"):
                    hits = _low_conf_hits(nxt, low_conf)
                    extracted[canonical] = {
                        "field": canonical,
                        "source_label": raw_line,
                        "raw_value": nxt,
                        "line_number": i + 1,
                        "low_confidence": bool(hits),
                        "low_confidence_tokens": hits,
                        "conflicting": False,
                    }
                    i += 1
        i += 1

    # Inline regex fallback strictly grounded in extracted text
    for canonical, fdef in schema_fields.items():
        if canonical in extracted:
            continue
        aliases = [fdef.get("label", ""), canonical.replace("_", " ")] + list(fdef.get("aliases", []))
        aliases = sorted({a.strip() for a in aliases if a and a.strip()}, key=len, reverse=True)
        for alias in aliases:
            escaped = re.escape(alias).replace(r"\ ", r"\s+")
            m = re.search(rf"\b{escaped}\b\s*[:#=-]\s*([^\n|;]+)", raw_text, re.IGNORECASE)
            if m:
                val = normalize_whitespace(m.group(1))
                if val:
                    hits = _low_conf_hits(val, low_conf)
                    extracted[canonical] = {
                        "field": canonical,
                        "source_label": alias,
                        "raw_value": val,
                        "line_number": None,
                        "low_confidence": bool(hits),
                        "low_confidence_tokens": hits,
                        "conflicting": False,
                    }
                    break

    return {
        "fields": extracted,
        "conflicts": conflicts,
        "unmapped_fields": unmapped,
    }
