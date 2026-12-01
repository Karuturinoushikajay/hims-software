from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.abdm import services
from apps.accounts.permissions import require_permission
from apps.common.exceptions import AppError


def _facility(request):
    facility = getattr(request, "facility", None)
    if not facility:
        raise AppError("No active facility.", code="no_facility")
    return facility


class AbhaLinkView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "abdm.read")
        return Response(
            services.list_links(facility, patient_id=request.query_params.get("patient_id") or "")
        )

    def post(self, request):
        return Response(
            services.link_abha(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )


class ConsentView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "abdm.read")
        return Response(
            services.list_consents(facility, patient_id=request.query_params.get("patient_id") or "")
        )

    def post(self, request):
        return Response(
            services.request_consent(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )


class ConsentDecideView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, consent_id):
        return Response(
            services.decide_consent(
                actor=request.user,
                facility=_facility(request),
                consent_id=consent_id,
                data=request.data,
                request=request,
            )
        )
