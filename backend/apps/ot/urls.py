from django.urls import path

from apps.ot.views import CaseStatusView, CaseView, IcuChartView, TheatreView

urlpatterns = [
    path("ot/theatres", TheatreView.as_view(), name="ot-theatres"),
    path("ot/cases", CaseView.as_view(), name="ot-cases"),
    path("ot/cases/<uuid:case_id>/status", CaseStatusView.as_view(), name="ot-case-status"),
    path("ot/icu-chart", IcuChartView.as_view(), name="ot-icu-chart"),
]
