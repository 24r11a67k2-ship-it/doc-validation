from django.urls import path
from . import views

urlpatterns = [
    path("health/", views.health_check, name="health"),
    path("schemas/", views.schemas_view, name="schemas"),
    path("analytics/", views.analytics_view, name="analytics"),
    path("audit/", views.global_audit, name="global_audit"),
    path("samples/", views.list_samples, name="list_samples"),
    path("samples/load/", views.load_sample_pair, name="load_sample_pair"),
    path("comparisons/upload/", views.upload_comparison, name="upload_comparison"),
    path("comparisons/", views.list_comparisons, name="list_comparisons"),
    path("comparisons/<uuid:comp_id>/", views.comparison_detail, name="comparison_detail"),
    path("comparisons/<uuid:comp_id>/extract/", views.extract_comparison, name="extract_comparison"),
    path("comparisons/<uuid:comp_id>/validate/", views.validate_comparison, name="validate_comparison"),
    path("comparisons/<uuid:comp_id>/compare/", views.compare_comparison, name="compare_comparison"),
    path("comparisons/<uuid:comp_id>/results/", views.comparison_results, name="comparison_results"),
    path("comparisons/<uuid:comp_id>/review/", views.review_comparison, name="review_comparison"),
    path("comparisons/<uuid:comp_id>/audit/", views.comparison_audit, name="comparison_audit"),
    path("comparisons/<uuid:comp_id>/report/", views.download_report, name="download_report"),
    path("comparisons/<uuid:comp_id>/document/<str:side>/", views.serve_private_document, name="serve_private_document"),
]
