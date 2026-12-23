from django.db import models


class ValidationSchema(models.Model):
    schema_id = models.CharField(max_length=100, db_index=True)
    version = models.PositiveIntegerField(default=1)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=100, db_index=True)
    description = models.TextField(blank=True, default="")
    fields_json = models.JSONField(default=dict)
    business_rules_json = models.JSONField(default=list)
    config_json = models.JSONField(default=dict)
    is_builtin = models.BooleanField(default=False)
    created_by = models.CharField(max_length=120, default="system")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("schema_id", "version")
        ordering = ["-is_builtin", "schema_id", "-version"]

    def to_dict(self):
        return {
            "schema_id": self.schema_id,
            "version": self.version,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "fields": self.fields_json,
            "business_rules": self.business_rules_json,
            "config": self.config_json,
            "is_builtin": self.is_builtin,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __str__(self):
        return f"{self.schema_id} v{self.version}"
