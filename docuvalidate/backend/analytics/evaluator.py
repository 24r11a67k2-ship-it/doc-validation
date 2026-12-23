from collections import defaultdict
from typing import Any


def _safe_div(num: float, den: float) -> float | None:
    if den == 0:
        return None
    return round(num / den, 4)


def evaluate_ground_truth(
    ground_truth_records: list[dict[str, Any]],
    documents_by_key: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """
    Evaluate field-validation-check accuracy against a labeled ground-truth dataset.
    Positive prediction = detected validation error on (document_key, field, check).

    Each ground-truth record supports:
      - document_id (or file_name matching an uploaded document)
      - field (e.g. 'email', 'age', 'phone_number', 'date', 'name')
      - check (e.g. 'INVALID_EMAIL', 'MISSING_MANDATORY_FIELD', 'OUT_OF_RANGE', 'FUTURE_DATE', 'ANY')
      - expected_valid (bool) OR expected_outcome ('valid' | 'invalid')
      - expected_error_type (optional str)
    """
    tp = fp = tn = fn = 0
    by_field = defaultdict(lambda: {"field": "", "tp": 0, "fp": 0, "tn": 0, "fn": 0})
    results: list[dict[str, Any]] = []
    skipped = 0

    for item in ground_truth_records:
        doc_key = str(item.get("document_id") or item.get("file_name") or "").strip()
        field = str(item.get("field") or "").strip()
        check = str(item.get("check") or item.get("expected_error_type") or "ANY").strip().upper()

        doc = documents_by_key.get(doc_key)
        if not doc or not field:
            skipped += 1
            continue

        if "expected_valid" in item:
            expected_error = not bool(item["expected_valid"])
        else:
            expected_error = str(item.get("expected_outcome", "valid")).strip().lower() in ("invalid", "error", "false", "0")

        val_res = doc.get("validation_result") or {}
        doc_errors = [e for e in val_res.get("errors", []) if e.get("field") == field]

        if check in ("ANY", "", "FIELD_VALIDATION"):
            predicted_error = any(e.get("severity") == "ERROR" for e in doc_errors)
            detected_types = [e.get("error_type") for e in doc_errors]
        else:
            predicted_error = any(str(e.get("error_type", "")).upper() == check for e in doc_errors)
            detected_types = [e.get("error_type") for e in doc_errors]

        if expected_error and predicted_error:
            outcome = "TP"
            tp += 1
            by_field[field]["tp"] += 1
        elif (not expected_error) and predicted_error:
            outcome = "FP"
            fp += 1
            by_field[field]["fp"] += 1
        elif (not expected_error) and (not predicted_error):
            outcome = "TN"
            tn += 1
            by_field[field]["tn"] += 1
        else:
            outcome = "FN"
            fn += 1
            by_field[field]["fn"] += 1

        by_field[field]["field"] = field
        results.append({
            "document_id": doc.get("document_id"),
            "file_name": doc.get("file_name"),
            "field": field,
            "check": check,
            "expected_outcome": "INVALID" if expected_error else "VALID",
            "predicted_outcome": "INVALID" if predicted_error else "VALID",
            "detected_error_types": detected_types,
            "classification": outcome,
        })

    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * precision * recall, precision + recall) if (precision is not None and recall is not None and (precision + recall) > 0) else None
    accuracy = _safe_div(tp + tn, tp + tn + fp + fn)

    field_breakdown = []
    for f, stats in sorted(by_field.items()):
        p = _safe_div(stats["tp"], stats["tp"] + stats["fp"])
        r = _safe_div(stats["tp"], stats["tp"] + stats["fn"])
        field_breakdown.append({
            **stats,
            "precision": p,
            "recall": r,
        })

    return {
        "total_checks_evaluated": tp + fp + tn + fn,
        "skipped_records": skipped,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "accuracy": accuracy,
        "by_field": field_breakdown,
        "results": results,
    }
