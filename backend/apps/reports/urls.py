from django.urls import path

from apps.reports.views import CatalogView, DashboardView, RunReportView

urlpatterns = [
    path("reports/catalog", CatalogView.as_view(), name="reports-catalog"),
    path("reports/run/<str:code>", RunReportView.as_view(), name="reports-run"),
    path("dashboard", DashboardView.as_view(), name="dashboard"),
]
