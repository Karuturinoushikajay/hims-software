from django.urls import path

from apps.common.demo import DemoInfoView
from apps.common.health import HealthView

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("demo", DemoInfoView.as_view(), name="demo-info"),
]
