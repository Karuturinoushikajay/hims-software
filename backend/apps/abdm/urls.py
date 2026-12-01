from django.urls import path

from apps.abdm.views import AbhaLinkView, ConsentDecideView, ConsentView

urlpatterns = [
    path("abdm/abha-links", AbhaLinkView.as_view(), name="abdm-abha-links"),
    path("abdm/consents", ConsentView.as_view(), name="abdm-consents"),
    path(
        "abdm/consents/<uuid:consent_id>/decide",
        ConsentDecideView.as_view(),
        name="abdm-consent-decide",
    ),
]
