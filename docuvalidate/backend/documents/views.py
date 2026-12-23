import csv
import io
import json
import uuid
from collections import Counter, defaultdict
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate
from django.http import FileResponse, HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from analytics.evaluator import evaluate_ground_truth
from ocr import get_ocr_status
from reports import generate_csv_report, generate_json_report, generate_pdf_report
from storage import get_storage_adapter, validate_file_upload
from users.auth import (
    IsAdminRole,
    IsAnyRole,
    IsOperatorOrAdmin,
    IsReviewerOrAdmin,
    get_user_role,
)
from users.models import AuthToken, RoleChoices, UserProfile
from validation.validator import ALLOWED_RULE_TYPES

from .services import process_single_document, revalidate_after_correction


def _public_doc(doc: dict, include_key: bool = False) -> dict:
    clean = dict(doc)
    if not include_key:
        clean.pop("storage_object_key", None)
    return clean


def _can_access_document(user, doc: dict) -> bool:
    role = get_user_role(user)
    if role in (RoleChoices.ADMIN, RoleChoices.REVIEWER):
        return True
    return doc.get("owner_username") == user.username


# ─── Health & Cloud Config ───────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    adapter = get_storage_adapter()
    return Response({
        "status": "ok",
        "service": "DocuValidate",
        "storage_mode": adapter.mode,
        "ocr": get_ocr_status(),
        "allowed_formats": sorted(settings.ALLOWED_EXTENSIONS),
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
        "allow_demo_data": settings.ALLOW_DEMO_DATA,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def cloud_config_view(request):
    """Return safe, non-secret storage and validation configuration."""
    return Response({
        "storage_mode": settings.STORAGE_MODE,
        "aws_region": settings.AWS_REGION,
        "s3_bucket_configured": bool(settings.AWS_S3_BUCKET),
        "s3_sse": settings.AWS_S3_SSE,
        "s3_presigned_expiry_seconds": settings.AWS_S3_PRESIGNED_EXPIRY_SECONDS,
        "dynamodb_documents_table": settings.DYNAMODB_DOCUMENTS_TABLE,
        "dynamodb_schemas_table": settings.DYNAMODB_SCHEMAS_TABLE,
        "dynamodb_audit_table": settings.DYNAMODB_AUDIT_TABLE,
        "dynamodb_item_size_threshold_bytes": settings.DYNAMODB_ITEM_SIZE_THRESHOLD_BYTES,
        "default_country": settings.DEFAULT_COUNTRY,
        "default_country_code": settings.DEFAULT_COUNTRY_CODE,
        "default_mobile_pattern": settings.DEFAULT_MOBILE_PATTERN,
        "default_duplicate_scope": settings.DEFAULT_DUPLICATE_SCOPE,
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
        "ocr_low_confidence_threshold": settings.OCR_LOW_CONFIDENCE_THRESHOLD,
        "credentials_exposure": "AWS credentials are never exposed to the frontend.",
    })


# ─── Auth ────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([AllowAny])
def auth_login(request):
    username = (request.data.get("username") or "").strip()
    password = request.data.get("password") or ""
    user = authenticate(username=username, password=password)
    if not user:
        return Response({"error": "Invalid username or password."}, status=status.HTTP_401_UNAUTHORIZED)
    token = AuthToken.issue_for_user(user)
    role = get_user_role(user)
    profile = UserProfile.objects.filter(user=user).first()
    return Response({
        "token": token.key,
        "user": {
            "username": user.username,
            "email": user.email,
            "role": role,
            "institution": profile.institution if profile else "Demo College",
        },
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_logout(request):
    if isinstance(request.auth, AuthToken):
        request.auth.delete()
    return Response({"message": "Logged out successfully."})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def auth_me(request):
    profile = UserProfile.objects.filter(user=request.user).first()
    return Response({
        "username": request.user.username,
        "email": request.user.email,
        "role": get_user_role(request.user),
        "institution": profile.institution if profile else "Demo College",
    })


# ─── Schemas ─────────────────────────────────────────────────────────────────

def _normalize_schema_fields(raw_fields) -> dict:
    if isinstance(raw_fields, dict):
        result = {}
        for k, v in raw_fields.items():
            fname = str(k).strip().lower().replace(" ", "_")
            if not fname:
                continue
            aliases = v.get("aliases") or []
            if isinstance(aliases, str):
                aliases = [a.strip() for a in aliases.split(",") if a.strip()]
            result[fname] = {**v, "label": v.get("label") or fname.replace("_", " ").title(), "aliases": aliases}
        return result
    if isinstance(raw_fields, list):
        result = {}
        for item in raw_fields:
            fname = str(item.get("name") or item.get("field") or "").strip().lower().replace(" ", "_")
            if not fname:
                continue
            aliases = item.get("aliases") or []
            if isinstance(aliases, str):
                aliases = [a.strip() for a in aliases.split(",") if a.strip()]
            result[fname] = {
                "label": item.get("label") or fname.replace("_", " ").title(),
                "type": item.get("type") or "string",
                "required": bool(item.get("required", False)),
                "pattern": item.get("pattern") or None,
                "minimum": item.get("minimum"),
                "maximum": item.get("maximum"),
                "allowed_values": item.get("allowed_values") or None,
                "unique_identifier": bool(item.get("unique_identifier", False)),
                "disallow_future": bool(item.get("disallow_future", False)),
                "aliases": aliases,
                "expected_format": item.get("expected_format") or item.get("type") or "string",
            }
        return result
    return {}


def _validate_rules(rules) -> list[dict]:
    valid = []
    for r in rules or []:
        if r.get("type") in ALLOWED_RULE_TYPES:
            valid.append(r)
    return valid


@api_view(["GET", "POST"])
def schemas_view(request):
    adapter = get_storage_adapter()
    if request.method == "GET":
        return Response({"schemas": adapter.list_schemas()})

    if get_user_role(request.user) != RoleChoices.ADMIN:
        return Response({"error": "Only Administrators can create schemas."}, status=status.HTTP_403_FORBIDDEN)

    name = (request.data.get("name") or "").strip()
    schema_id = (request.data.get("schema_id") or name.lower().replace(" ", "_")).strip()
    fields = _normalize_schema_fields(request.data.get("fields"))
    if not name or not schema_id or not fields:
        return Response({"error": "name, schema_id, and at least one field are required."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        created = adapter.create_schema(
            {
                "schema_id": schema_id,
                "version": 1,
                "name": name,
                "category": request.data.get("category") or schema_id,
                "description": request.data.get("description") or "",
                "fields": fields,
                "business_rules": _validate_rules(request.data.get("business_rules")),
                "config": request.data.get("config") or {"country": settings.DEFAULT_COUNTRY, "country_code": settings.DEFAULT_COUNTRY_CODE},
            },
            actor=request.user.username,
        )
    except Exception as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(created, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([IsAnyRole])
def schema_detail(request, schema_id):
    adapter = get_storage_adapter()
    version = request.query_params.get("version")
    schema = adapter.get_schema(schema_id, int(version) if version else None)
    if not schema:
        return Response({"error": "Schema not found."}, status=status.HTTP_404_NOT_FOUND)
    versions = [s for s in adapter.list_schemas() if s["schema_id"] == schema_id]
    return Response({**schema, "versions": versions})


@api_view(["POST"])
@permission_classes([IsAdminRole])
def schema_create_version(request, schema_id):
    adapter = get_storage_adapter()
    fields = _normalize_schema_fields(request.data.get("fields")) if request.data.get("fields") else None
    try:
        created = adapter.create_schema_version(
            schema_id,
            {
                "name": request.data.get("name"),
                "description": request.data.get("description"),
                "fields": fields,
                "business_rules": _validate_rules(request.data.get("business_rules")) if request.data.get("business_rules") is not None else None,
                "config": request.data.get("config"),
            },
            actor=request.user.username,
        )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
    return Response(created, status=status.HTTP_201_CREATED)


# ─── Documents Upload, List, Process, Validation, File Preview ───────────────

@api_view(["POST"])
@permission_classes([IsOperatorOrAdmin])
def upload_documents(request):
    adapter = get_storage_adapter()
    files = request.FILES.getlist("files") or request.FILES.getlist("file") or []
    if not files:
        single = request.FILES.get("document")
        if single:
            files = [single]
    if not files:
        return Response({"error": "At least one document file is required."}, status=status.HTTP_400_BAD_REQUEST)

    category = (request.data.get("document_category") or "identity_profile").strip()
    schema_id = (request.data.get("schema_id") or category).strip()
    auto_process = str(request.data.get("auto_process", "true")).lower() in ("1", "true", "yes")
    schema = adapter.get_schema(schema_id) or adapter.get_schema("identity_profile")
    if not schema:
        return Response({"error": f"Schema '{schema_id}' not found."}, status=status.HTTP_400_BAD_REQUEST)

    profile = UserProfile.objects.filter(user=request.user).first()
    institution = profile.institution if profile else "Demo College"

    uploaded_results = []
    errors = []

    for f in files:
        try:
            validate_file_upload(f.name, f.size)
            doc_id = str(uuid.uuid4())
            content = f.read()
            key, mime = adapter.save_file(doc_id, f.name, content)
            doc = adapter.create_document({
                "document_id": doc_id,
                "file_name": f.name,
                "file_size": len(content),
                "mime_type": mime,
                "storage_object_key": key,
                "owner_username": request.user.username,
                "institution": institution,
                "document_category": category,
                "schema_id": schema["schema_id"],
                "schema_version": schema["version"],
                "schema_snapshot": schema,
                "processing_status": "UPLOADED",
            })
            adapter.append_audit_event(
                document_id=doc_id,
                event_type="DOCUMENT_UPLOADED",
                actor=request.user.username,
                summary=f"Uploaded '{f.name}' ({len(content)} bytes).",
                details={"file_name": f.name, "schema_id": schema["schema_id"], "schema_version": schema["version"]},
            )
            adapter.append_audit_event(
                document_id=doc_id,
                event_type="DOCUMENT_STORED",
                actor=request.user.username,
                summary=f"Stored privately via {adapter.mode} storage.",
                details={"storage_mode": adapter.mode},
            )
            if auto_process:
                doc = process_single_document(doc_id, actor=request.user.username)
            uploaded_results.append(_public_doc(doc))
        except Exception as exc:
            # Independent per-file failure so bulk uploads never abort the whole batch
            errors.append({"file_name": f.name, "error": str(exc)})

    http_status = status.HTTP_201_CREATED if uploaded_results else status.HTTP_400_BAD_REQUEST
    return Response({
        "documents": uploaded_results,
        "uploaded_count": len(uploaded_results),
        "failed_count": len(errors),
        "errors": errors,
    }, status=http_status)


@api_view(["GET"])
@permission_classes([IsAnyRole])
def list_documents(request):
    adapter = get_storage_adapter()
    docs = adapter.list_documents(include_text=False)
    role = get_user_role(request.user)
    if role == RoleChoices.OPERATOR:
        docs = [d for d in docs if d.get("owner_username") == request.user.username]

    status_filter = (request.query_params.get("status") or "").strip().upper()
    cat_filter = (request.query_params.get("category") or "").strip().lower()
    search = (request.query_params.get("search") or "").strip().lower()

    if status_filter:
        docs = [d for d in docs if (d.get("processing_status") or "").upper() == status_filter]
    if cat_filter:
        docs = [d for d in docs if (d.get("document_category") or "").lower() == cat_filter]
    if search:
        docs = [
            d for d in docs
            if search in str(d.get("document_id", "")).lower()
            or search in str(d.get("file_name", "")).lower()
            or search in str((d.get("normalized_fields") or {}).get("name", "")).lower()
            or search in str((d.get("normalized_fields") or {}).get("email", "")).lower()
        ]

    # Simple pagination
    try:
        page = max(1, int(request.query_params.get("page", 1)))
        page_size = min(100, max(1, int(request.query_params.get("page_size", 50))))
    except (ValueError, TypeError):
        page, page_size = 1, 50
    total = len(docs)
    sliced = docs[(page - 1) * page_size : page * page_size]
    return Response({
        "documents": [_public_doc(d) for d in sliced],
        "count": total,
        "page": page,
        "page_size": page_size,
    })


@api_view(["GET"])
@permission_classes([IsAnyRole])
def document_detail(request, doc_id):
    adapter = get_storage_adapter()
    doc = adapter.get_document(str(doc_id))
    if not doc:
        return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
    if not _can_access_document(request.user, doc):
        return Response({"error": "You are not authorized to view this document."}, status=status.HTTP_403_FORBIDDEN)
    return Response(_public_doc(doc))


@api_view(["POST"])
@permission_classes([IsOperatorOrAdmin])
def process_document(request, doc_id):
    adapter = get_storage_adapter()
    doc = adapter.get_document(str(doc_id))
    if not doc:
        return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
    if not _can_access_document(request.user, doc):
        return Response({"error": "Not authorized."}, status=status.HTTP_403_FORBIDDEN)
    updated = process_single_document(str(doc_id), actor=request.user.username)
    return Response(_public_doc(updated))


@api_view(["GET"])
@permission_classes([IsAnyRole])
def document_validation(request, doc_id):
    adapter = get_storage_adapter()
    doc = adapter.get_document(str(doc_id))
    if not doc:
        return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
    if not _can_access_document(request.user, doc):
        return Response({"error": "Not authorized."}, status=status.HTTP_403_FORBIDDEN)
    return Response({
        "document_id": doc["document_id"],
        "file_name": doc["file_name"],
        "document_category": doc["document_category"],
        "schema_id": doc["schema_id"],
        "schema_version": doc["schema_version"],
        "processing_status": doc["processing_status"],
        "extraction_method": doc["extraction_method"],
        "ocr_confidence": doc["ocr_confidence"],
        "processing_time_ms": doc["processing_time_ms"],
        "extracted_text": doc.get("extracted_text", ""),
        "extracted_fields": doc.get("extracted_fields", {}),
        "original_extracted_fields": doc.get("original_extracted_fields", {}),
        "normalized_fields": doc.get("normalized_fields", {}),
        "validation_result": doc.get("validation_result", {}),
        "manual_corrections": doc.get("manual_corrections", []),
        "review_notes": doc.get("review_notes", ""),
    })


@api_view(["GET"])
@permission_classes([IsAnyRole])
def document_file_preview(request, doc_id):
    adapter = get_storage_adapter()
    doc = adapter.get_document(str(doc_id))
    if not doc:
        return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
    if not _can_access_document(request.user, doc):
        return Response({"error": "Not authorized."}, status=status.HTTP_403_FORBIDDEN)

    if adapter.mode == "aws":
        url = adapter.get_presigned_url(doc["storage_object_key"])
        return Response({"presigned_url": url, "expires_in": settings.AWS_S3_PRESIGNED_EXPIRY_SECONDS})

    try:
        path = adapter.get_local_path(doc["storage_object_key"])
    except PermissionError:
        return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
    if not path.is_file():
        return Response({"error": "File missing from storage."}, status=status.HTTP_404_NOT_FOUND)
    resp = FileResponse(path.open("rb"), content_type=doc.get("mime_type") or "application/octet-stream")
    resp["Content-Disposition"] = f'inline; filename="{doc["file_name"]}"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ─── Manual Review & Queue ───────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsReviewerOrAdmin])
def review_queue(request):
    adapter = get_storage_adapter()
    docs = [
        _public_doc(d)
        for d in adapter.list_documents(include_text=False)
        if d.get("processing_status") == "NEEDS_REVIEW"
    ]
    return Response({"documents": docs, "count": len(docs)})


@api_view(["POST"])
@permission_classes([IsReviewerOrAdmin])
def review_document(request, doc_id):
    adapter = get_storage_adapter()
    doc = adapter.get_document(str(doc_id))
    if not doc:
        return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)

    action = (request.data.get("action") or "correct").strip().lower()
    reason = (request.data.get("reason") or request.data.get("notes") or "").strip()
    corrections = request.data.get("corrections") or []
    reviewer = request.user.username

    if corrections or action in ("correct", "revalidate"):
        doc = revalidate_after_correction(str(doc_id), corrections, reviewer_id=reviewer, reason=reason)

    if action == "approve":
        blocking = (doc.get("validation_result") or {}).get("blocking_error_count", 0)
        if blocking > 0:
            return Response(
                {"error": f"Cannot approve document with {blocking} unresolved blocking validation error(s)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        doc = adapter.update_document(str(doc_id), {"processing_status": "VALIDATED", "review_notes": reason, "reviewer_id": reviewer})
        adapter.append_audit_event(
            document_id=str(doc_id),
            event_type="DOCUMENT_APPROVED",
            actor=reviewer,
            summary=f"Document approved by {reviewer}.",
            details={"reason": reason},
        )
    elif action == "reject":
        if not reason:
            return Response({"error": "A rejection reason is required."}, status=status.HTTP_400_BAD_REQUEST)
        doc = adapter.update_document(str(doc_id), {"processing_status": "REJECTED", "review_notes": reason, "reviewer_id": reviewer})
        adapter.append_audit_event(
            document_id=str(doc_id),
            event_type="DOCUMENT_REJECTED",
            actor=reviewer,
            summary=f"Document rejected by {reviewer}.",
            details={"reason": reason},
        )

    return Response(_public_doc(doc))


# ─── Audit History (Append-Only Read Only) ───────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAnyRole])
def document_audit(request, doc_id):
    adapter = get_storage_adapter()
    doc = adapter.get_document(str(doc_id))
    if not doc:
        return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
    if not _can_access_document(request.user, doc):
        return Response({"error": "Not authorized."}, status=status.HTTP_403_FORBIDDEN)
    return Response({"document_id": str(doc_id), "events": adapter.list_audit_events(str(doc_id)), "append_only": True})


@api_view(["GET"])
@permission_classes([IsAnyRole])
def global_audit(request):
    adapter = get_storage_adapter()
    event_type = (request.query_params.get("event_type") or "").strip().upper()
    doc_id = (request.query_params.get("document_id") or "").strip() or None
    events = adapter.list_audit_events(document_id=doc_id, limit=400)
    if event_type:
        events = [e for e in events if (e.get("event_type") or "").upper() == event_type]
    return Response({"events": events, "count": len(events), "append_only": True})


# ─── Reports ─────────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAnyRole])
def document_report(request, doc_id):
    adapter = get_storage_adapter()
    doc = adapter.get_document(str(doc_id))
    if not doc:
        return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
    if not _can_access_document(request.user, doc):
        return Response({"error": "Not authorized."}, status=status.HTTP_403_FORBIDDEN)
    fmt = (request.query_params.get("format") or "pdf").strip().lower()
    short_id = str(doc_id)[:8]
    if fmt == "json":
        resp = HttpResponse(generate_json_report(doc), content_type="application/json; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="docuvalidate_{short_id}.json"'
        return resp
    if fmt == "csv":
        resp = HttpResponse(generate_csv_report(doc), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="docuvalidate_{short_id}.csv"'
        return resp
    if fmt == "pdf":
        resp = HttpResponse(generate_pdf_report(doc), content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="docuvalidate_{short_id}.pdf"'
        return resp
    return Response({"error": "Format must be pdf, csv, or json."}, status=status.HTTP_400_BAD_REQUEST)


# ─── Dashboard, Analytics & Evaluation ───────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAnyRole])
def dashboard_view(request):
    adapter = get_storage_adapter()
    docs = adapter.list_documents(include_text=False)
    status_counts = Counter(d.get("processing_status") or "UPLOADED" for d in docs)
    cat_counts = Counter(d.get("document_category") or "unknown" for d in docs)
    err_counts = Counter()
    daily = defaultdict(lambda: {"date": "", "count": 0, "validated": 0, "needs_review": 0})
    times = []

    for d in docs:
        if d.get("processing_time_ms") is not None:
            times.append(int(d["processing_time_ms"]))
        for err in d.get("validation_errors") or []:
            err_counts[err.get("error_type", "UNKNOWN")] += 1
        day = str(d.get("created_at") or "")[:10]
        if day:
            daily[day]["date"] = day
            daily[day]["count"] += 1
            if d.get("processing_status") == "VALIDATED":
                daily[day]["validated"] += 1
            elif d.get("processing_status") == "NEEDS_REVIEW":
                daily[day]["needs_review"] += 1

    total = len(docs)
    validated = status_counts.get("VALIDATED", 0)
    success_rate = round((validated / total) * 100, 2) if total else None
    avg_time = round(sum(times) / len(times), 1) if times else None

    return Response({
        "total_documents": total,
        "validated_count": validated,
        "needs_review_count": status_counts.get("NEEDS_REVIEW", 0),
        "rejected_count": status_counts.get("REJECTED", 0),
        "failed_count": status_counts.get("PROCESSING_FAILED", 0),
        "validation_success_rate": success_rate,
        "average_processing_time_ms": avg_time,
        "status_distribution": [{"status": k, "count": v} for k, v in status_counts.items()],
        "category_distribution": [{"category": k, "count": v} for k, v in cat_counts.items()],
        "common_errors": [{"error_type": k, "count": v} for k, v in err_counts.most_common(8)],
        "daily_activity": [daily[k] for k in sorted(daily.keys())[-14:]],
        "recent_documents": [_public_doc(d) for d in docs[:8]],
        "recent_activity": adapter.list_audit_events(limit=10),
    })


@api_view(["GET"])
@permission_classes([IsAnyRole])
def analytics_view(request):
    adapter = get_storage_adapter()
    docs = adapter.list_documents(include_text=False)
    err_by_field = Counter()
    err_by_type = Counter()