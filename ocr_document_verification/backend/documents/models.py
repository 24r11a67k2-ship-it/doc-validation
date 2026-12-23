import uuid
from django.db import models


class ComparisonRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schema_slug = models.CharField(max_length=100, db_index=True)
    schema_name = models.CharField(max_length=150)
    schema_version = models.CharField(max_length=32, default="1.0.0")
    schema_snapshot = models.JSONField(default=dict)
    fuzzy_threshold = models.FloatField(default=85.0)

    status = models.CharField(max_length=40, default="UPLOADED", db_index=True)
    verification_status = models.CharField(max_length=60, null=True, blank=True, db_index=True)
    match_percentage = models.FloatField(null=True, blank=True)

    review_status = models.CharField(max_length=40, default="PENDING")
    review_notes = models.TextField(blank=True, default="")
    reviewer_id = models.CharField(max_length=120, blank=True, default="")

    # Document A (Reference)
    doc_a_filename = models.CharField(max_length=255)
    doc_a_storage_key = models.CharField(max_length=500)
    doc_a_size = models.BigIntegerField(default=0)
    doc_a_mime_type = models.CharField(max_length=120, default="application/octet-stream")
    doc_a_extracted_text = models.TextField(blank=True, default="")
    doc_a_extraction_meta = models.JSONField(default=dict)
    doc_a_ocr_confidence = models.FloatField(null=True, blank=True)
    doc_a_ocr_used = models.BooleanField(default=False)
    doc_a_extracted_fields = models.JSONField(default=dict)
    doc_a_original_extracted_fields = models.JSONField(default=dict)
    doc_a_normalized_fields = models.JSONField(default=dict)
    doc_a_normalization_meta = models.JSONField(default=dict)
    doc_a_validation = models.JSONField(default=dict)

    # Document B (Verification)
    doc_b_filename = models.CharField(max_length=255)
    doc_b_storage_key = models.CharField(max_length=500)
    doc_b_size = models.BigIntegerField(default=0)
    doc_b_mime_type = models.CharField(max_length=120, default="application/octet-stream")
    doc_b_extracted_text = models.TextField(blank=True, default="")
    doc_b_extraction_meta = models.JSONField(default=dict)
    doc_b_ocr_confidence = models.FloatField(null=True, blank=True)
    doc_b_ocr_used = models.BooleanField(default=False)
    doc_b_extracted_fields = models.JSONField(default=dict)
    doc_b_original_extracted_fields = models.JSONField(default=dict)
    doc_b_normalized_fields = models.JSONField(default=dict)
    doc_b_normalization_meta = models.JSONField(default=dict)
    doc_b_validation = models.JSONField(default=dict)

    # Comparison & Manual Corrections
    comparison_result = models.JSONField(default=dict)
    manual_corrections = models.JSONField(default=list)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    extracted_at = models.DateTimeField(null=True, blank=True)
    validated_at = models.DateTimeField(null=True, blank=True)
    compared_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def to_dict(self, include_text: bool = True) -> dict:
        data = {
            "id": str(self.id),
            "schema_slug": self.schema_slug,
            "schema_name": self.schema_name,
            "schema_version": self.schema_version,
            "schema_snapshot": self.schema_snapshot,
            "fuzzy_threshold": self.fuzzy_threshold,
            "status": self.status,
            "verification_status": self.verification_status,
            "match_percentage": self.match_percentage,
            "review_status": self.review_status,
            "review_notes": self.review_notes,
            "reviewer_id": self.reviewer_id,
            "doc_a_filename": self.doc_a_filename,
            "doc_a_storage_key": self.doc_a_storage_key,
            "doc_a_size": self.doc_a_size,
            "doc_a_mime_type": self.doc_a_mime_type,
            "doc_a_ocr_confidence": self.doc_a_ocr_confidence,
            "doc_a_ocr_used": self.doc_a_ocr_used,
            "doc_a_extraction_meta": self.doc_a_extraction_meta,
            "doc_a_extracted_fields": self.doc_a_extracted_fields,
            "doc_a_original_extracted_fields": self.doc_a_original_extracted_fields,
            "doc_a_normalized_fields": self.doc_a_normalized_fields,
            "doc_a_normalization_meta": self.doc_a_normalization_meta,
            "doc_a_validation": self.doc_a_validation,
            "doc_b_filename": self.doc_b_filename,
            "doc_b_storage_key": self.doc_b_storage_key,
            "doc_b_size": self.doc_b_size,
            "doc_b_mime_type": self.doc_b_mime_type,
            "doc_b_ocr_confidence": self.doc_b_ocr_confidence,
            "doc_b_ocr_used": self.doc_b_ocr_used,
            "doc_b_extraction_meta": self.doc_b_extraction_meta,
            "doc_b_extracted_fields": self.doc_b_extracted_fields,
            "doc_b_original_extracted_fields": self.doc_b_original_extracted_fields,
            "doc_b_normalized_fields": self.doc_b_normalized_fields,
            "doc_b_normalization_meta": self.doc_b_normalization_meta,
            "doc_b_validation": self.doc_b_validation,
            "comparison_result": self.comparison_result,
            "manual_corrections": self.manual_corrections,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "extracted_at": self.extracted_at.isoformat() if self.extracted_at else None,
            "validated_at": self.validated_at.isoformat() if self.validated_at else None,
            "compared_at": self.compared_at.isoformat() if self.compared_at else None,
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
        }
        if include_text:
            data["doc_a_extracted_text"] = self.doc_a_extracted_text
            data["doc_b_extracted_text"] = self.doc_b_extracted_text
        return data
