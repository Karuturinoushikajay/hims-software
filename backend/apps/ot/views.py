from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import require_permission
from apps.common.exceptions import AppError
from apps.ot import services


def _facility(request):
    facility = getattr(request, "facility", None)
    if not facility:
        raise AppError("No active facility.", code="no_facility")
    return facility


class TheatreView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "ot.read")
        return Response(services.list_theatres(facility))

    def post(self, request):
        return Response(
            services.create_theatre(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )


class CaseView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "ot.read")
        return Response(services.list_cases(facility, on_date=request.query_params.get("date") or ""))

    def post(self, request):
        return Response(
            services.schedule_case(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )


class CaseStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, case_id):
        return Response(
            services.update_case_status(
                actor=request.user,
                facility=_facility(request),
                case_id=case_id,
                data=request.data,
                request=request,
            )
        )


class IcuChartView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "ot.read")
        admission_id = request.query_params.get("admission_id")
        if not admission_id:
            raise AppError("admission_id is required.", code="validation")
        return Response(services.list_icu(facility, admission_id))

    def post(self, request):
        return Response(
            services.add_icu_entry(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )
