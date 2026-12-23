import secrets
from django.conf import settings
from django.db import models


class RoleChoices(models.TextChoices):
    ADMIN = "ADMIN", "Administrator"
    OPERATOR = "OPERATOR", "Document Operator"
    REVIEWER = "REVIEWER", "Reviewer"


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=RoleChoices.choices, default=RoleChoices.OPERATOR)
    institution = models.CharField(max_length=150, default="Demo College")

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class AuthToken(models.Model):
    key = models.CharField(max_length=64, primary_key=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="docuvalidate_tokens")
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def issue_for_user(cls, user):
        token = cls.objects.create(key=secrets.token_hex(24), user=user)
        return token
