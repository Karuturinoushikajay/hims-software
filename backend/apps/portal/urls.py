from django.urls import path

from apps.portal.views import PortalLoginView, PortalMeView

urlpatterns = [
    path("portal/login", PortalLoginView.as_view(), name="portal-login"),
    path("portal/me", PortalMeView.as_view(), name="portal-me"),
]
