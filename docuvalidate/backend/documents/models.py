import uuid
from django.db import models


class DocumentStatus(models.TextChoices):
    UPLOADED = "UPLOADED", "Uploaded"
    PROCESSING = "PROCESSING", "Processing"
    VALIDATED = "VALIDATED", "Validated"
    NEEDS_REVIEW = "NEEDS_REVIEW", "Needs Review"
    REJECTED = "REJECTED", "Rejected"
    PROCESSING_FAILED = "PROCESSING_FAILED", "Processing Failed"


class DocumentRecord(models.Model):
    document_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file_name = models.CharField(max_length=255)
    file_size = models.BigIntegerField(default=0)
    mime_type = models.CharField(max_length=120, default="application/octet-stream")
    storage_object_key = models.CharField(max_length=500)
    storage_backend = models.CharField(max_length=32, default="local")
    owner_username = models.CharField(max_length=120, db_index=True, default="system")
    institution = models.CharField(max_length=150, default="Demo College")

    document_category = models.CharField(max_length=100, db_index=True)
    schema_id = models.CharField(max_length=100, db_index=True)
    schema_version = models.PositiveIntegerField(default=1)
    schema_snapshot = models.JSONField(default=dict)

    extraction_method = models.CharField(max_length=60, blank=True, default="")
    ocr_used = models.BooleanField(default=False)
    ocr_confidence = models.FloatField(null=True, blank=True)
    extracted_text = models.TextField(blank=True, default="")
    extraction_meta = models.JSONField(default=dict)

    extracted_fields = models.JSONField(default=dict)
    original_extracted_fields = models.JSONField(default=dict)
    normalized_fields = models.JSONField(default=dict)
    normalization_meta = models.JSONField(default=dict)

    validation_result = models.JSONField(default=dict)
    validation_errors = models.JSONField(default=list)
    processing_status = models.CharField(
        max_length=32,
        choices=DocumentStatus.choices,
        default=DocumentStatus.UPLOADED,
        db_index=True,
    )
    processing_time_ms = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")

    review_notes = models.TextField(blank=True, default="")
    reviewer_id = models.CharField(max_length=120, blank=True, default="")
    manual_corrections = models.JSONField(default=list)
    is_synthetic_demo = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def to_dict(self, include_text: bool = True) -> dict:
        data = {
            "document_id": str(self.document_id),
            "file_name": self.file_name,
            "file_size": self.file_size,
            "mime_type": self.mime_type,
            "storage_object_key": self.storage_object_key,
            "storage_backend": self.storage_backend,
            "owner_username": self.owner_username,
            "institution": self.institution,
            "document_category": self.document_category,
            "schema_id": self.schema_id,
            "schema_version": self.schema_version,
            "schema_snapshot": self.schema_snapshot,
            "extraction_method": self.extraction_method,
            "ocr_used": self.ocr_used,
            "ocr_confidence": self.ocr_confidence,
            "extraction_meta": self.extraction_meta,
            "extracted_fields": self.extracted_fields,
            "original_extracted_fields": self.original_extracted_fields,
            "normalized_fields": self.normalized_fields,
            "normalization_meta": self.normalization_meta,
            "validation_result": self.validation_result,
            "validation_errors": self.validation_errors,
            "processing_status": self.processing_status,
            "processing_time_ms": self.processing_time_ms,
            "error_message": self.error_message,
            "review_notes": self.review_notes,
            "reviewer_id": self.reviewer_id,
            "manual_corrections": self.manual_corrections,
            "is_synthetic_demo": self.is_synthetic_demo,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_text:
            data["extracted_text"] = self.extracted_text
        return data
