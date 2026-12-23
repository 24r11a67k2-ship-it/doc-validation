import uuid
from django.db import models


class AuditEvent(models.Model):
    """
    Append-only immutable audit event log.
    Existing records cannot be updated or deleted.
    """

    event_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    comparison_id = models.CharField(max_length=64, db_index=True)
    event_type = models.CharField(max_length=64, db_index=True)
    actor = models.CharField(max_length=120, default="system")
    summary = models.TextField(blank=True, default="")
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
            "comparison_id": self.comparison_id,
            "event_type": self.event_type,
            "actor": self.actor,
            "summary": self.summary,
            "details": self.details_json,
            "timestamp": self.created_at.isoformat() if self.created_at else None,
        }

    def __str__(self):
        return f"[{self.event_type}] {self.comparison_id} @ {self.created_at}"
