import uuid
from django.db import models


class AuditEvent(models.Model):
    """
    Append-only immutable audit event record.
    Update and delete operations are blocked at the application level.
    """

    event_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document_id = models.CharField(max_length=64, db_index=True)
    event_type = models.CharField(max_length=64, db_index=True)
    actor = models.CharField(max_length=120, default="system")
    summary = models.TextField(blank=True, default="")
    previous_values = models.JSONField(default=dict)
    updated_values = models.JSONField(default=dict)
    details_json = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Audit events are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Audit events are append-only and cannot be deleted.")

    def to_dict(self):
        return {
            "event_id": str(self.event_id),
            "document_id": self.document_id,
            "event_type": self.event_type,
            "actor": self.actor,
            "summary": self.summary,
            "previous_values": self.previous_values,
            "updated_values": self.updated_values,
            "details": self.details_json,
            "timestamp": self.created_at.isoformat() if self.created_at else None,
        }
