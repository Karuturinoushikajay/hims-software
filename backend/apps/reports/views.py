from __future__ import annotations

from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import AppError
from apps.reports import exports, services


def _facility(request):
    facility = getattr(request, "facility", None)
    if not facility:
        raise AppError("No active facility.", code="no_facility")
    return facility


class CatalogView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        return Response(services.list_catalog(facility, request.user))


class RunReportView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        facility = _facility(request)
        params = request.data.get("params") if isinstance(request.data, dict) else {}
        if params is None:
            params = {}
        if not isinstance(params, dict):
            # Allow flat body as params.
            params = {k: v for k, v in request.data.items() if k != "format"}
        fmt = str(request.data.get("format") or request.query_params.get("format") or "json").lower()
        result = services.execute_report(
            actor=request.user,
            facility=facility,
            code=code,
            params=params,
            request=request,
        )
        title = next((c["name"] for c in services.list_catalog(facility, request.user) if c["code"] == code), code)
        if fmt == "csv" or fmt == "xlsx":
            body = exports.to_csv(result)
            response = HttpResponse(body, content_type="text/csv")
            response["Content-Disposition"] = f'attachment; filename="{code}.csv"'
            return response
        if fmt == "pdf":
            body = exports.to_pdf(result, title=title)
            response = HttpResponse(body, content_type="application/pdf")
            response["Content-Disposition"] = f'attachment; filename="{code}.pdf"'
            return response
        return Response(result)


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        return Response(services.get_dashboard(actor=request.user, facility=facility))
