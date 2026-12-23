import json
import mimetypes
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings

from audit.models import AuditEvent
from documents.models import DocumentRecord
from schemas.defaults import BUILTIN_SCHEMAS
from schemas.models import ValidationSchema


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_filename(name: str) -> str:
    return Path(name).name.replace("..", "_").strip() or "document"


def validate_file_upload(filename: str, size: int) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(settings.ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file format '{ext}'. Allowed: {allowed}.")
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if size > max_bytes:
        raise ValueError(f"File '{filename}' exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.")
    return ext


def _to_dynamo(obj: Any) -> Any:
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _to_dynamo(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_dynamo(v) for v in obj]
    return obj


def _from_dynamo(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    if isinstance(obj, dict):
        return {k: _from_dynamo(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_dynamo(v) for v in obj]
    return obj


class LocalStorageAdapter:
    mode = "local"

    # --- File Storage (private local directory) ---
    def save_file(self, document_id: str, filename: str, content: bytes) -> tuple[str, str]:
        ext = validate_file_upload(filename, len(content))
        safe = _sanitize_filename(filename)
        folder = settings.LOCAL_STORAGE_DIR / str(document_id)
        folder.mkdir(parents=True, exist_ok=True)
        key = f"{document_id}/original{ext}"
        target = settings.LOCAL_STORAGE_DIR / key
        target.write_bytes(content)
        mime, _ = mimetypes.guess_type(safe)
        return key, mime or "application/octet-stream"

    def read_file_bytes(self, object_key: str) -> bytes:
        base = settings.LOCAL_STORAGE_DIR.resolve()
        target = (base / object_key).resolve()
        if base not in target.parents:
            raise PermissionError("Invalid storage object path.")
        return target.read_bytes()

    def get_local_path(self, object_key: str) -> Path:
        base = settings.LOCAL_STORAGE_DIR.resolve()
        target = (base / object_key).resolve()
        if base not in target.parents:
            raise PermissionError("Invalid storage object path.")
        return target

    def get_presigned_url(self, object_key: str) -> str | None:
        return None

    # --- Schemas ---
    def ensure_builtin_schemas(self) -> None:
        for item in BUILTIN_SCHEMAS:
            ValidationSchema.objects.get_or_create(
                schema_id=item["schema_id"],
                version=item["version"],
                defaults={
                    "name": item["name"],
                    "category": item["category"],
                    "description": item["description"],
                    "fields_json": item["fields"],
                    "business_rules_json": item["business_rules"],
                    "config_json": item.get("config", {}),
                    "is_builtin": True,
                    "created_by": "system",
                },
            )

    def list_schemas(self) -> list[dict[str, Any]]:
        self.ensure_builtin_schemas()
        return [s.to_dict() for s in ValidationSchema.objects.all()]

    def get_schema(self, schema_id: str, version: int | None = None) -> dict[str, Any] | None:
        self.ensure_builtin_schemas()
        qs = ValidationSchema.objects.filter(schema_id=schema_id)
        if version is not None:
            qs = qs.filter(version=int(version))
        obj = qs.order_by("-version").first()
        return obj.to_dict() if obj else None

    def create_schema(self, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
        schema_id = payload["schema_id"]
        version = int(payload.get("version") or 1)
        obj = ValidationSchema.objects.create(
            schema_id=schema_id,
            version=version,
            name=payload["name"],
            category=payload.get("category") or schema_id,
            description=payload.get("description", ""),
            fields_json=payload["fields"],
            business_rules_json=payload.get("business_rules", []),
            config_json=payload.get("config", {}),
            is_builtin=False,
            created_by=actor,
        )
        return obj.to_dict()

    def create_schema_version(self, schema_id: str, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
        latest = ValidationSchema.objects.filter(schema_id=schema_id).order_by("-version").first()
        if not latest:
            raise ValueError(f"Schema '{schema_id}' not found.")
        next_ver = latest.version + 1
        obj = ValidationSchema.objects.create(
            schema_id=schema_id,
            version=next_ver,
            name=payload.get("name") or latest.name,
            category=payload.get("category") or latest.category,
            description=payload.get("description") if payload.get("description") is not None else latest.description,
            fields_json=payload.get("fields") or latest.fields_json,
            business_rules_json=payload.get("business_rules") if payload.get("business_rules") is not None else latest.business_rules_json,
            config_json=payload.get("config") or latest.config_json,
            is_builtin=False,
            created_by=actor,
        )
        return obj.to_dict()

    # --- Documents ---
    def create_document(self, data: dict[str, Any]) -> dict[str, Any]:
        rec = DocumentRecord.objects.create(
            document_id=uuid.UUID(data["document_id"]),
            file_name=data["file_name"],
            file_size=int(data["file_size"]),
            mime_type=data.get("mime_type", "application/octet-stream"),
            storage_object_key=data["storage_object_key"],
            storage_backend="local",
            owner_username=data.get("owner_username", "system"),
            institution=data.get("institution", "Demo College"),
            document_category=data["document_category"],
            schema_id=data["schema_id"],
            schema_version=int(data["schema_version"]),
            schema_snapshot=data["schema_snapshot"],
            processing_status=data.get("processing_status", "UPLOADED"),
            is_synthetic_demo=bool(data.get("is_synthetic_demo", False)),
        )
        return rec.to_dict()

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        try:
            uid = uuid.UUID(str(document_id))
        except (ValueError, TypeError):
            return None
        rec = DocumentRecord.objects.filter(document_id=uid).first()
        return rec.to_dict() if rec else None

    def update_document(self, document_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        try:
            uid = uuid.UUID(str(document_id))
        except (ValueError, TypeError):
            return None
        rec = DocumentRecord.objects.filter(document_id=uid).first()
        if not rec:
            return None
        for k, v in updates.items():
            if hasattr(rec, k):
                setattr(rec, k, v)
        rec.save()
        return rec.to_dict()

    def list_documents(self, include_text: bool = False) -> list[dict[str, Any]]:
        return [r.to_dict(include_text=include_text) for r in DocumentRecord.objects.all().order_by("-created_at")]

    # --- Audit (append-only) ---
    def append_audit_event(
        self,
        document_id: str,
        event_type: str,
        actor: str = "system",
        summary: str = "",
        previous_values: dict | None = None,
        updated_values: dict | None = None,
        details: dict | None = None,
    ) -> dict[str, Any]:
        ev = AuditEvent.objects.create(
            document_id=str(document_id),
            event_type=event_type,
            actor=actor or "system",
            summary=summary,
            previous_values=previous_values or {},
            updated_values=updated_values or {},
            details_json=details or {},
        )
        return ev.to_dict()

    def list_audit_events(self, document_id: str | None = None, limit: int = 300) -> list[dict[str, Any]]:
        qs = AuditEvent.objects.all().order_by("-created_at")
        if document_id:
            qs = qs.filter(document_id=str(document_id))
        return [e.to_dict() for e in qs[:limit]]


class AWSStorageAdapter:
    """
    Production AWS adapter using Boto3 standard credential provider chain:
    - Private encrypted S3 storage for uploaded documents & large text artifacts
    - DynamoDB tables: Documents (PK document_id), Schemas (PK schema_id, SK version),
      AuditHistory (PK document_id, SK event_id with conditional writes)
    """

    mode = "aws"

    def __init__(self, s3_client=None, dynamodb_resource=None) -> None:
        import boto3

        if s3_client is not None:
            self.s3 = s3_client
        else:
            self.s3 = boto3.client("s3", region_name=settings.AWS_REGION)

        if dynamodb_resource is not None:
            self.dynamodb = dynamodb_resource
        else:
            kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
            if settings.DYNAMODB_ENDPOINT_URL:
                kwargs["endpoint_url"] = settings.DYNAMODB_ENDPOINT_URL
            self.dynamodb = boto3.resource("dynamodb", **kwargs)

        self.bucket = settings.AWS_S3_BUCKET
        self.docs_table = self.dynamodb.Table(settings.DYNAMODB_DOCUMENTS_TABLE)
        self.schemas_table = self.dynamodb.Table(settings.DYNAMODB_SCHEMAS_TABLE)
        self.audit_table = self.dynamodb.Table(settings.DYNAMODB_AUDIT_TABLE)

    # --- S3 Private Encrypted File Storage ---
    def save_file(self, document_id: str, filename: str, content: bytes) -> tuple[str, str]:
        ext = validate_file_upload(filename, len(content))
        safe = _sanitize_filename(filename)
        key = f"documents/{document_id}/original{ext}"
        mime, _ = mimetypes.guess_type(safe)
        mime = mime or "application/octet-stream"
        self.s3.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=content,
            ContentType=mime,
            ServerSideEncryption=settings.AWS_S3_SSE,
        )
        return key, mime

    def read_file_bytes(self, object_key: str) -> bytes:
        resp = self.s3.get_object(Bucket=self.bucket, Key=object_key)
        return resp["Body"].read()

    def get_local_path(self, object_key: str) -> Path:
        import tempfile
        data = self.read_file_bytes(object_key)
        ext = Path(object_key).suffix or ".bin"
        tmp = Path(tempfile.gettempdir()) / f"docuvalidate_{uuid.uuid4().hex}{ext}"
        tmp.write_bytes(data)
        return tmp

    def get_presigned_url(self, object_key: str) -> str | None:
        return self.s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=settings.AWS_S3_PRESIGNED_EXPIRY_SECONDS,
        )

    def _offload_large_text_if_needed(self, document_id: str, item: dict[str, Any]) -> dict[str, Any]:
        encoded = json.dumps(item, default=str).encode("utf-8")
        if len(encoded) > settings.DYNAMODB_ITEM_SIZE_THRESHOLD_BYTES and item.get("extracted_text"):
            artifact_key = f"artifacts/{document_id}/extracted_text.txt"
            self.s3.put_object(
                Bucket=self.bucket,
                Key=artifact_key,
                Body=item["extracted_text"].encode("utf-8"),
                ContentType="text/plain; charset=utf-8",
                ServerSideEncryption=settings.AWS_S3_SSE,
            )
            item = dict(item)
            item["extracted_text"] = ""
            item["extracted_text_s3_key"] = artifact_key
        return item

    # --- Schemas (PK: schema_id, SK: version) ---
    def ensure_builtin_schemas(self) -> None:
        for s in BUILTIN_SCHEMAS:
            payload = {
                "schema_id": s["schema_id"],
                "version": s["version"],
                "name": s["name"],
                "category": s["category"],
                "description": s["description"],
                "fields": s["fields"],
                "business_rules": s["business_rules"],
                "config": s.get("config", {}),
                "is_builtin": True,
                "created_by": "system",
                "created_at": _now_iso(),
            }
            try:
                self.schemas_table.put_item(
                    Item=_to_dynamo(payload),
                    ConditionExpression="attribute_not_exists(schema_id) AND attribute_not_exists(version)",
                )
            except Exception:
                pass

    def list_schemas(self) -> list[dict[str, Any]]:
        self.ensure_builtin_schemas()
        items = _from_dynamo(self.schemas_table.scan().get("Items", []))
        items.sort(key=lambda x: (not x.get("is_builtin", False), x.get("schema_id", ""), -int(x.get("version", 1))))
        return items

    def get_schema(self, schema_id: str, version: int | None = None) -> dict[str, Any] | None:
        self.ensure_builtin_schemas()
        if version is not None:
            resp = self.schemas_table.get_item(Key={"schema_id": schema_id, "version": int(version)})
            return _from_dynamo(resp["Item"]) if resp.get("Item") else None
        from boto3.dynamodb.conditions import Key
        resp = self.schemas_table.query(
            KeyConditionExpression=Key("schema_id").eq(schema_id),
            ScanIndexForward=False,
            Limit=1,
        )
        items = resp.get("Items", [])
        return _from_dynamo(items[0]) if items else None

    def create_schema(self, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
        item = {
            "schema_id": payload["schema_id"],
            "version": int(payload.get("version") or 1),
            "name": payload["name"],
            "category": payload.get("category") or payload["schema_id"],
            "description": payload.get("description", ""),
            "fields": payload["fields"],
            "business_rules": payload.get("business_rules", []),
            "config": payload.get("config", {}),
            "is_builtin": False,
            "created_by": actor,
            "created_at": _now_iso(),
        }
        self.schemas_table.put_item(
            Item=_to_dynamo(item),
            ConditionExpression="attribute_not_exists(schema_id) AND attribute_not_exists(version)",
        )
        return item

    def create_schema_version(self, schema_id: str, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
        latest = self.get_schema(schema_id)
        if not latest:
            raise ValueError(f"Schema '{schema_id}' not found.")
        next_ver = int(latest["version"]) + 1
        item = {
            "schema_id": schema_id,
            "version": next_ver,
            "name": payload.get("name") or latest["name"],
            "category": payload.get("category") or latest["category"],
            "description": payload.get("description") if payload.get("description") is not None else latest.get("description", ""),
            "fields": payload.get("fields") or latest["fields"],
            "business_rules": payload.get("business_rules") if payload.get("business_rules") is not None else latest.get("business_rules", []),
            "config": payload.get("config") or latest.get("config", {}),
            "is_builtin": False,
            "created_by": actor,
            "created_at": _now_iso(),
        }
        self.schemas_table.put_item(Item=_to_dynamo(item))
        return item

    # --- Documents (PK: document_id) ---
    def create_document(self, data: dict[str, Any]) -> dict[str, Any]:
        now = _now_iso()
        item = {
            "document_id": data["document_id"],
            "file_name": data["file_name"],
            "file_size": int(data["file_size"]),
            "mime_type": data.get("mime_type", "application/octet-stream"),
            "storage_object_key": data["storage_object_key"],
            "storage_backend": "aws",
            "owner_username": data.get("owner_username", "system"),
            "institution": data.get("institution", "Demo College"),
            "document_category": data["document_category"],
            "schema_id": data["schema_id"],
            "schema_version": int(data["schema_version"]),
            "schema_snapshot": data["schema_snapshot"],
            "extraction_method": "",
            "ocr_used": False,
            "ocr_confidence": None,
            "extracted_text": "",
            "extraction_meta": {},
            "extracted_fields": {},
            "original_extracted_fields": {},
            "normalized_fields": {},
            "normalization_meta": {},
            "validation_result": {},
            "validation_errors": [],
            "processing_status": data.get("processing_status", "UPLOADED"),
            "processing_time_ms": None,
            "error_message": "",
            "review_notes": "",
            "reviewer_id": "",
            "manual_corrections": [],
            "is_synthetic_demo": bool(data.get("is_synthetic_demo", False)),
            "created_at": now,
            "updated_at": now,
        }
        self.docs_table.put_item(Item=_to_dynamo(item), ConditionExpression="attribute_not_exists(document_id)")
        return item

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        resp = self.docs_table.get_item(Key={"document_id": str(document_id)})
        item = resp.get("Item")
        if not item:
            return None
        doc = _from_dynamo(item)
        if doc.get("extracted_text_s3_key") and not doc.get("extracted_text"):
            try:
                doc["extracted_text"] = self.read_file_bytes(doc["extracted_text_s3_key"]).decode("utf-8")
            except Exception:
                pass
        return doc

    def update_document(self, document_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        current = self.get_document(document_id)
        if not current:
            return None
        current.update(updates)
        current["updated_at"] = _now_iso()
        storable = self._offload_large_text_if_needed(document_id, current)
        self.docs_table.put_item(Item=_to_dynamo(storable))
        return current

    def list_documents(self, include_text: bool = False) -> list[dict[str, Any]]:
        items = _from_dynamo(self.docs_table.scan().get("Items", []))
        items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        if not include_text:
            for item in items:
                item.pop("extracted_text", None)
        return items

    # --- AuditHistory (PK: document_id, SK: event_id, conditional write) ---
    def append_audit_event(
        self,
        document_id: str,
        event_type: str,
        actor: str = "system",
        summary: str = "",
        previous_values: dict | None = None,
        updated_values: dict | None = None,
        details: dict | None = None,
    ) -> dict[str, Any]:
        event = {
            "document_id": str(document_id),
            "event_id": str(uuid.uuid4()),
            "event_type": event_type,
            "timestamp": _now_iso(),
            "actor": actor or "system",
            "summary": summary,
            "previous_values": previous_values or {},
            "updated_values": updated_values or {},
            "details": details or {},
        }
        self.audit_table.put_item(
            Item=_to_dynamo(event),
            ConditionExpression="attribute_not_exists(document_id) AND attribute_not_exists(event_id)",
        )
        return event

    def list_audit_events(self, document_id: str | None = None, limit: int = 300) -> list[dict[str, Any]]:
        if document_id:
            from boto3.dynamodb.conditions import Key
            resp = self.audit_table.query(KeyConditionExpression=Key("document_id").eq(str(document_id)))
        else:
            resp = self.audit_table.scan()
        items = _from_dynamo(resp.get("Items", []))
        items.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
        return items[:limit]


_cached_adapter: LocalStorageAdapter | AWSStorageAdapter | None = None


def get_storage_adapter() -> LocalStorageAdapter | AWSStorageAdapter:
    global _cached_adapter
    mode = getattr(settings, "STORAGE_MODE", "local").lower()
    if mode == "aws":
        if not isinstance(_cached_adapter, AWSStorageAdapter):
            _cached_adapter = AWSStorageAdapter()
        return _cached_adapter
    if not isinstance(_cached_adapter, LocalStorageAdapter):
        _cached_adapter = LocalStorageAdapter()
    return _cached_adapter
