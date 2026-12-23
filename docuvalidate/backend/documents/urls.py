from django.urls import path
from . import views

urlpatterns = [
    path("health/", views.health_check, name="health"),
    path("cloud-config/", views.cloud_config_view, name="cloud_config"),
    path("auth/login/", views.auth_login, name="auth_login"),
    path("auth/logout/", views.auth_logout, name="auth_logout"),
    path("auth/me/", views.auth_me, name="auth_me"),
    path("documents/upload/", views.upload_documents, name="upload_documents"),
    path("documents/", views.list_documents, name="list_documents"),
    path("documents/<uuid:doc_id>/", views.document_detail, name="document_detail"),
    path("documents/<uuid:doc_id>/process/", views.process_document, name="process_document"),
    path("documents/<uuid:doc_id>/validation/", views.document_validation, name="document_validation"),
    path("documents/<uuid:doc_id>/review/", views.review_document, name="review_document"),
    path("documents/<uuid:doc_id>/audit/", views.document_audit, name="document_audit"),
    path("documents/<uuid:doc_id>/report/", views.document_report, name="document_report"),
    path("documents/<uuid:doc_id>/file/", views.document_file_preview, name="document_file_preview"),
    path("schemas/", views.schemas_view, name="schemas"),
    path("schemas/<str:schema_id>/", views.schema_detail, name="schema_detail"),
    path("schemas/<str:schema_id>/versions/", views.schema_create_version, name="schema_create_version"),
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("review-queue/", views.review_queue, name="review_queue"),
    path("audit/", views.global_audit, name="global_audit"),
    path("analytics/", views.analytics_view, name="analytics"),
    path("evaluation/run/", views.run_evaluation, name="run_evaluation"),
    path("demo/load/", views.load_demo_data, name="load_demo_data"),
]
