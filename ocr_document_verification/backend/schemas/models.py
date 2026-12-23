import uuid
from django.db import models


class DocumentSchema(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=100, unique=True)
    name = models.CharField(max_length=150)
    document_type = models.CharField(max_length=80)
    version = models.CharField(max_length=32, default="1.0.0")
    description = models.TextField(blank=True, default="")
    fields_json = models.JSONField(default=list)
    business_rules_json = models.JSONField(default=list)
    is_builtin = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_builtin", "name"]

    def to_dict(self):
        return {
            "id": str(self.id),
            "slug": self.slug,
            "name": self.name,
            "document_type": self.document_type,
            "version": self.version,
            "description": self.description,
            "fields": self.fields_json,
            "business_rules": self.business_rules_json,
            "is_builtin": self.is_builtin,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __str__(self):
        return f"{self.name} (v{self.version})"
