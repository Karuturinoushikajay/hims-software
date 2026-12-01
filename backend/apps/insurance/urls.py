from django.urls import path

from apps.insurance.views import (
    ClaimDecideView,
    ClaimSettleView,
    ClaimSubmitView,
    ClaimView,
    PreAuthDecideView,
    PreAuthSubmitView,
    PreAuthView,
)

urlpatterns = [
    path("insurance/preauths", PreAuthView.as_view(), name="insurance-preauths"),
    path(
        "insurance/preauths/<uuid:preauth_id>/submit",
        PreAuthSubmitView.as_view(),
        name="insurance-preauth-submit",
    ),
    path(
        "insurance/preauths/<uuid:preauth_id>/decide",
        PreAuthDecideView.as_view(),
        name="insurance-preauth-decide",
    ),
    path("insurance/claims", ClaimView.as_view(), name="insurance-claims"),
    path(
        "insurance/claims/<uuid:claim_id>/submit",
        ClaimSubmitView.as_view(),
        name="insurance-claim-submit",
    ),
    path(
        "insurance/claims/<uuid:claim_id>/decide",
        ClaimDecideView.as_view(),
        name="insurance-claim-decide",
    ),
    path(
        "insurance/claims/<uuid:claim_id>/settle",
        ClaimSettleView.as_view(),
        name="insurance-claim-settle",
    ),
]
