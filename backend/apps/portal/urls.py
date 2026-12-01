from django.urls import path

from apps.portal.views import PortalLoginView, PortalMeView, PortalVerifyView

urlpatterns = [
    path("portal/login", PortalLoginView.as_view(), name="portal-login"),
    path("portal/verify", PortalVerifyView.as_view(), name="portal-verify"),
    path("portal/me", PortalMeView.as_view(), name="portal-me"),
]
