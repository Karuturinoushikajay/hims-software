from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import require_permission
from apps.ai_assist import services
from apps.common.exceptions import AppError


def _facility(request):
    facility = getattr(request, "facility", None)
    if not facility:
        raise AppError("No active facility.", code="no_facility")
    return facility


class SuggestionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "ai.request")
        return Response(
            services.list_suggestions(
                facility,
                visit_id=request.query_params.get("visit_id") or "",
                status=request.query_params.get("status") or "",
            )
        )

    def post(self, request):
        return Response(
            services.request_suggestion(
                actor=request.user, facility=_facility(request), data=request.data, request=request
            ),
            status=201,
        )


class SuggestionReviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, suggestion_id):
        return Response(
            services.review_suggestion(
                actor=request.user,
                facility=_facility(request),
                suggestion_id=suggestion_id,
                data=request.data,
                request=request,
            )
        )
