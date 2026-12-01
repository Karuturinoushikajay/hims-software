from __future__ import annotations

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import AppError
from apps.portal import services


def _facility(request):
    facility = getattr(request, "facility", None)
    if not facility:
        raise AppError("No active facility.", code="no_facility")
    return facility


class PortalLoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        # Portal login needs an active facility on the session, or facility_code in body.
        facility = getattr(request, "facility", None)
        if not facility:
            from apps.organizations.models import Facility

            code = str(request.data.get("facility_code") or "DMSH").strip()
            try:
                facility = Facility.objects.get(code=code, is_active=True)
            except Facility.DoesNotExist as exc:
                raise AppError("Facility not found.", code="not_found") from exc
        return Response(
            services.start_login(
                facility=facility,
                uhid=str(request.data.get("uhid") or ""),
                mobile=str(request.data.get("mobile") or ""),
                request=request,
            )
        )


class PortalVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        facility = getattr(request, "facility", None)
        if not facility:
            from apps.organizations.models import Facility

            code = str(request.data.get("facility_code") or "DMSH").strip()
            try:
                facility = Facility.objects.get(code=code, is_active=True)
            except Facility.DoesNotExist as exc:
                raise AppError("Facility not found.", code="not_found") from exc
        return Response(
            services.verify_login(
                facility=facility,
                uhid=str(request.data.get("uhid") or ""),
                mobile=str(request.data.get("mobile") or ""),
                otp=str(request.data.get("otp") or ""),
                request=request,
            )
        )


class PortalMeView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        facility = _resolve_facility(request)
        patient = services.patient_from_request(request, facility)
        return Response(services.snapshot(facility, patient))


def _resolve_facility(request):
    facility = getattr(request, "facility", None)
    if facility:
        return facility
    from apps.organizations.models import Facility

    code = request.query_params.get("facility_code") or "DMSH"
    try:
        return Facility.objects.get(code=code, is_active=True)
    except Facility.DoesNotExist as exc:
        raise AppError("Facility not found.", code="not_found") from exc
