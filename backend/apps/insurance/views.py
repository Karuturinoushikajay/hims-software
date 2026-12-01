from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import require_permission
from apps.common.exceptions import AppError
from apps.insurance import services


def _facility(request):
    facility = getattr(request, "facility", None)
    if not facility:
        raise AppError("No active facility.", code="no_facility")
    return facility


class PreAuthView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "insurance.read")
        return Response(services.list_preauths(facility, status=request.query_params.get("status") or ""))

    def post(self, request):
        return Response(
            services.create_preauth(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )


class PreAuthSubmitView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, preauth_id):
        return Response(
            services.submit_preauth(
                actor=request.user, facility=_facility(request), preauth_id=preauth_id, request=request
            )
        )


class PreAuthDecideView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, preauth_id):
        return Response(
            services.decide_preauth(
                actor=request.user,
                facility=_facility(request),
                preauth_id=preauth_id,
                data=request.data,
                request=request,
            )
        )


class ClaimView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "insurance.read")
        return Response(services.list_claims(facility, status=request.query_params.get("status") or ""))

    def post(self, request):
        return Response(
            services.create_claim(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )


class ClaimSubmitView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, claim_id):
        return Response(
            services.submit_claim(
                actor=request.user, facility=_facility(request), claim_id=claim_id, request=request
            )
        )


class ClaimDecideView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, claim_id):
        return Response(
            services.decide_claim(
                actor=request.user,
                facility=_facility(request),
                claim_id=claim_id,
                data=request.data,
                request=request,
            )
        )


class ClaimSettleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, claim_id):
        return Response(
            services.settle_claim(
                actor=request.user,
                facility=_facility(request),
                claim_id=claim_id,
                data=request.data,
                request=request,
            )
        )
