from django.apps import AppConfig
from django.db.utils import OperationalError, ProgrammingError


class SchemasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "schemas"

    def ready(self):
        try:
            from schemas.defaults import BUILTIN_SCHEMAS
            from schemas.models import DocumentSchema

            valid_slugs = [s["slug"] for s in BUILTIN_SCHEMAS]
            DocumentSchema.objects.exclude(slug__in=valid_slugs).delete()

            for s in BUILTIN_SCHEMAS:
                DocumentSchema.objects.update_or_create(
                    slug=s["slug"],
                    defaults={
                        "name": s["name"],
                        "document_type": s["document_type"],
                        "version": s["version"],
                        "description": s["description"],
                        "fields_json": s["fields"],
                        "business_rules_json": s.get("business_rules", []),
                        "is_builtin": s.get("is_builtin", True),
                    },
                )
        except (OperationalError, ProgrammingError):
            pass