import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.utils.text import slugify

from audit.models import AuditEvent
from documents.models import ComparisonRecord
from schemas.defaults import BUILTIN_SCHEMAS
from schemas.models import DocumentSchema


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_dynamo(value: Any) -> Any:
    """Recursively convert floats to Decimal for boto3 DynamoDB compatibility."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(value: Any) -> Any:
    """Recursively convert Decimal back to int/float for JSON serialization."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    return value


class SQLiteRepository:
    backend_name = "sqlite"

    def ensure_builtin_schemas(self) -> None:
        for item in BUILTIN_SCHEMAS:
            DocumentSchema.objects.get_or_create(
                slug=item["slug"],
                defaults={
                    "name": item["name"],
                    "document_type": item["document_type"],
                    "version": item["version"],
                    "description": item["description"],
                    "fields_json": item["fields"],
                    "business_rules_json": item.get("business_rules", []),
                    "is_builtin": True,
                },
            )

    def list_schemas(self) -> list[dict[str, Any]]:
        self.ensure_builtin_schemas()
        return [s.to_dict() for s in DocumentSchema.objects.all()]

    def get_schema(self, identifier: str) -> dict[str, Any] | None:
        self.ensure_builtin_schemas()
        qs = DocumentSchema.objects.filter(slug=identifier)
        obj = qs.first()
        if not obj:
            try:
                obj = DocumentSchema.objects.filter(id=uuid.UUID(str(identifier))).first()
            except (ValueError, TypeError):
                obj = None
        return obj.to_dict() if obj else None

    def create_schema(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name", "")).strip()
        if not name:
            raise ValueError("Schema name is required.")
        raw_slug = payload.get("slug") or name
        base_slug = slugify(raw_slug) or f"schema-{uuid.uuid4().hex[:6]}"
        slug = base_slug
        counter = 1
        while DocumentSchema.objects.filter(slug=slug).exists():
            counter += 1
            slug = f"{base_slug}-{counter}"

        obj = DocumentSchema.objects.create(
            slug=slug,
            name=name,
            document_type=str(payload.get("document_type") or "custom").strip(),
            version=str(payload.get("version") or "1.0.0").strip(),
            description=str(payload.get("description") or "").strip(),
            fields_json=payload.get("fields") or [],
            business_rules_json=payload.get("business_rules") or [],
            is_builtin=False,
        )
        return obj.to_dict()

    def create_comparison(self, data: dict[str, Any]) -> dict[str, Any]:
        comp_id = data.get("id") or str(uuid.uuid4())
        rec = ComparisonRecord.objects.create(
            id=uuid.UUID(comp_id),
            schema_slug=data["schema_slug"],
            schema_name=data["schema_name"],
            schema_version=data["schema_version"],
            schema_snapshot=data["schema_snapshot"],
            fuzzy_threshold=float(data.get("fuzzy_threshold", settings.DEFAULT_FUZZY_THRESHOLD)),
            status=data.get("status", "UPLOADED"),
            doc_a_filename=data["doc_a_filename"],
            doc_a_storage_key=data["doc_a_storage_key"],
            doc_a_size=int(data["doc_a_size"]),
            doc_a_mime_type=data.get("doc_a_mime_type", "application/octet-stream"),
            doc_b_filename=data["doc_b_filename"],
            doc_b_storage_key=data["doc_b_storage_key"],
            doc_b_size=int(data["doc_b_size"]),
            doc_b_mime_type=data.get("doc_b_mime_type", "application/octet-stream"),
        )
        return rec.to_dict()

    def get_comparison(self, comp_id: str) -> dict[str, Any] | None:
        try:
            uid = uuid.UUID(str(comp_id))
        except (ValueError, TypeError):
            return None
        rec = ComparisonRecord.objects.filter(id=uid).first()
        return rec.to_dict() if rec else None

    def update_comparison(self, comp_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        try:
            uid = uuid.UUID(str(comp_id))
        except (ValueError, TypeError):
            return None
        rec = ComparisonRecord.objects.filter(id=uid).first()
        if not rec:
            return None
        for key, value in updates.items():
            if hasattr(rec, key):
                setattr(rec, key, value)
        rec.save()
        return rec.to_dict()

    def list_comparisons(self) -> list[dict[str, Any]]:
        return [rec.to_dict(include_text=False) for rec in ComparisonRecord.objects.all().order_by("-created_at")]

    def append_audit_event(
        self,
        comparison_id: str,
        event_type: str,
        actor: str = "system",
        summary: str = "",
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = AuditEvent.objects.create(
            comparison_id=str(comparison_id),
            event_type=event_type,
            actor=actor or "system",
            summary=summary,
            details_json=details or {},
        )
        return event.to_dict()

    def list_audit_events(self, comparison_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        qs = AuditEvent.objects.all().order_by("-created_at")
        if comparison_id:
            qs = qs.filter(comparison_id=str(comparison_id))
        return [e.to_dict() for e in qs[:limit]]


class DynamoDBRepository:
    """
    AWS DynamoDB repository using boto3.
    Credentials are loaded strictly from environment variables / IAM role — never exposed to frontend.
    Audit events use conditional writes (attribute_not_exists) to enforce append-only immutability.
    """

    backend_name = "dynamodb"

    def __init__(self) -> None:
        import boto3

        kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
        if settings.DYNAMODB_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.DYNAMODB_ENDPOINT_URL
        self.dynamodb = boto3.resource("dynamodb", **kwargs)
        self.comparisons_table = self.dynamodb.Table(settings.DYNAMODB_COMPARISONS_TABLE)
        self.schemas_table = self.dynamodb.Table(settings.DYNAMODB_SCHEMAS_TABLE)
        self.audit_table = self.dynamodb.Table(settings.DYNAMODB_AUDIT_TABLE)

    def ensure_builtin_schemas(self) -> None:
        for item in BUILTIN_SCHEMAS:
            payload = {
                "id": item["slug"],
                "slug": item["slug"],
                "name": item["name"],
                "document_type": item["document_type"],
                "version": item["version"],
                "description": item["description"],
                "fields": item["fields"],
                "business_rules": item.get("business_rules", []),
                "is_builtin": True,
                "created_at": _utcnow_iso(),
                "updated_at": _utcnow_iso(),
            }
            try:
                self.schemas_table.put_item(
                    Item=_to_dynamo(payload),
                    ConditionExpression="attribute_not_exists(slug)",
                )
            except self.dynamodb.meta.client.exceptions.ConditionalCheckFailedException:
                pass

    def list_schemas(self) -> list[dict[str, Any]]:
        self.ensure_builtin_schemas()
        items = _from_dynamo(self.schemas_table.scan().get("Items", []))
        items.sort(key=lambda x: (not x.get("is_builtin", False), x.get("name", "")))
        return items

    def get_schema(self, identifier: str) -> dict[str, Any] | None:
        self.ensure_builtin_schemas()
        resp = self.schemas_table.get_item(Key={"slug": identifier})
        item = resp.get("Item")
        if item:
            return _from_dynamo(item)
        return None

    def create_schema(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name", "")).strip()
        if not name:
            raise ValueError("Schema name is required.")
        slug = re.sub(r"[^a-z0-9-]+", "-", str(payload.get("slug") or name).lower()).strip("-")
        if not slug:
            slug = f"schema-{uuid.uuid4().hex[:6]}"
        now = _utcnow_iso()
        item = {
            "id": slug,
            "slug": slug,
            "name": name,
            "document_type": str(payload.get("document_type") or "custom").strip(),
            "version": str(payload.get("version") or "1.0.0").strip(),
            "description": str(payload.get("description") or "").strip(),
            "fields": payload.get("fields") or [],
            "business_rules": payload.get("business_rules") or [],
            "is_builtin": False,
            "created_at": now,
            "updated_at": now,
        }
        self.schemas_table.put_item(
            Item=_to_dynamo(item),
            ConditionExpression="attribute_not_exists(slug)",
        )
        return item

    def create_comparison(self, data: dict[str, Any]) -> dict[str, Any]:
        comp_id = data.get("id") or str(uuid.uuid4())
        now = _utcnow_iso()
        record = {
            "id": comp_id,
            "schema_slug": data["schema_slug"],
            "schema_name": data["schema_name"],
            "schema_version": data["schema_version"],
            "schema_snapshot": data["schema_snapshot"],
            "fuzzy_threshold": float(data.get("fuzzy_threshold", settings.DEFAULT_FUZZY_THRESHOLD)),
            "status": data.get("status", "UPLOADED"),
            "verification_status": None,
            "match_percentage": None,
            "review_status": "PENDING",
            "review_notes": "",
            "reviewer_id": "",
            "doc_a_filename": data["doc_a_filename"],
            "doc_a_storage_key": data["doc_a_storage_key"],
            "doc_a_size": int(data["doc_a_size"]),
            "doc_a_mime_type": data.get("doc_a_mime_type", "application/octet-stream"),
            "doc_a_extracted_text": "",
            "doc_a_extraction_meta": {},
            "doc_a_ocr_confidence": None,
            "doc_a_ocr_used": False,
            "doc_a_extracted_fields": {},
            "doc_a_original_extracted_fields": {},
            "doc_a_normalized_fields": {},
            "doc_a_normalization_meta": {},
            "doc_a_validation": {},
            "doc_b_filename": data["doc_b_filename"],
            "doc_b_storage_key": data["doc_b_storage_key"],
            "doc_b_size": int(data["doc_b_size"]),
            "doc_b_mime_type": data.get("doc_b_mime_type", "application/octet-stream"),
            "doc_b_extracted_text": "",
            "doc_b_extraction_meta": {},
            "doc_b_ocr_confidence": None,
            "doc_b_ocr_used": False,
            "doc_b_extracted_fields": {},
            "doc_b_original_extracted_fields": {},
            "doc_b_normalized_fields": {},
            "doc_b_normalization_meta": {},
            "doc_b_validation": {},
            "comparison_result": {},
            "manual_corrections": [],
            "created_at": now,
            "updated_at": now,
            "extracted_at": None,
            "validated_at": None,
            "compared_at": None,
            "reviewed_at": None,
        }
        self.comparisons_table.put_item(
            Item=_to_dynamo(record),
            ConditionExpression="attribute_not_exists(id)",
        )
        return record

    def get_comparison(self, comp_id: str) -> dict[str, Any] | None:
        resp = self.comparisons_table.get_item(Key={"id": str(comp_id)})
        item = resp.get("Item")
        return _from_dynamo(item) if item else None

    def update_comparison(self, comp_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        current = self.get_comparison(comp_id)
        if not current:
            return None
        current.update(updates)
        current["updated_at"] = _utcnow_iso()
        self.comparisons_table.put_item(Item=_to_dynamo(current))
        return current

    def list_comparisons(self) -> list[dict[str, Any]]:
        items = _from_dynamo(self.comparisons_table.scan().get("Items", []))
        items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return items

    def append_audit_event(
        self,
        comparison_id: str,
        event_type: str,
        actor: str = "system",
        summary: str = "",
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = {
            "event_id": str(uuid.uuid4()),
            "comparison_id": str(comparison_id),
            "event_type": event_type,
            "actor": actor or "system",
            "summary": summary,
            "details": details or {},
            "timestamp": _utcnow_iso(),
        }
        # Conditional write strictly prevents overwriting any existing audit record
        self.audit_table.put_item(
            Item=_to_dynamo(event),
            ConditionExpression="attribute_not_exists(event_id)",
        )
        return event

    def list_audit_events(self, comparison_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if comparison_id:
            from boto3.dynamodb.conditions import Attr

            resp = self.audit_table.scan(FilterExpression=Attr("comparison_id").eq(str(comparison_id)))
        else:
            resp = self.audit_table.scan()
        items = _from_dynamo(resp.get("Items", []))
        items.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
        return items[:limit]


_cached_repo: SQLiteRepository | DynamoDBRepository | None = None


def get_repository() -> SQLiteRepository | DynamoDBRepository:
    global _cached_repo
    backend = getattr(settings, "STORAGE_BACKEND", "sqlite").lower()
    if backend == "dynamodb":
        if not isinstance(_cached_repo, DynamoDBRepository):
            _cached_repo = DynamoDBRepository()
        return _cached_repo
    if not isinstance(_cached_repo, SQLiteRepository):
        _cached_repo = SQLiteRepository()
    return _cached_repo
