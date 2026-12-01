from __future__ import annotations

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounting import services
from apps.accounts.permissions import require_permission
from apps.billing.services import facility_today
from apps.common.exceptions import AppError


def _facility(request):
    facility = getattr(request, "facility", None)
    if not facility:
        raise AppError("No active facility.", code="no_facility")
    return facility


class HeadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "accounting.read")
        return Response(services.list_heads(facility))

    def post(self, request):
        facility = _facility(request)
        return Response(
            services.create_head(
                actor=request.user, facility=facility, data=request.data, request=request
            ),
            status=201,
        )


class AccountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "accounting.read")
        active_only = request.query_params.get("all") != "1"
        return Response(services.list_accounts(facility, active_only=active_only))

    def post(self, request):
        facility = _facility(request)
        return Response(
            services.create_account(
                actor=request.user, facility=facility, data=request.data, request=request
            ),
            status=201,
        )


class VoucherView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "accounting.read")
        return Response(
            services.list_vouchers(
                facility,
                date_from=parse_date(str(request.query_params.get("date_from") or "")),
                date_to=parse_date(str(request.query_params.get("date_to") or "")),
            )
        )

    def post(self, request):
        facility = _facility(request)
        return Response(
            services.post_voucher(
                actor=request.user, facility=facility, data=request.data, request=request
            ),
            status=201,
        )


class CancelVoucherView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, voucher_id):
        facility = _facility(request)
        return Response(
            services.cancel_voucher(
                actor=request.user,
                facility=facility,
                voucher_id=voucher_id,
                reason=str(request.data.get("reason") or ""),
                request=request,
            )
        )


class DayBookView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "accounting.read")
        on_date = parse_date(str(request.query_params.get("date") or "")) or facility_today(facility)
        return Response(services.day_book(facility, on_date=on_date))


class LedgerView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "accounting.read")
        account_id = request.query_params.get("account_id")
        if not account_id:
            raise AppError("account_id is required.", code="validation")
        return Response(
            services.ledger(
                facility,
                account_id=account_id,
                date_from=parse_date(str(request.query_params.get("date_from") or "")),
                date_to=parse_date(str(request.query_params.get("date_to") or "")),
            )
        )


class TrialBalanceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "accounting.read")
        as_of = parse_date(str(request.query_params.get("as_of") or ""))
        return Response(services.trial_balance(facility, as_of=as_of))


class TallyExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        facility = _facility(request)
        require_permission(request.user, facility, "accounting.read")
        csv_text = services.tally_export_csv(
            facility,
            date_from=parse_date(str(request.query_params.get("date_from") or "")),
            date_to=parse_date(str(request.query_params.get("date_to") or "")),
        )
        response = HttpResponse(csv_text, content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="tally-export.csv"'
        return response
