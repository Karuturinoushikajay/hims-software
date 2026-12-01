"""Parameterized report runners over live HIMS data."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.accounting.services import day_book, ledger, trial_balance
from apps.billing.models import Bill, CommissionEntry, Payment, PaymentMode
from apps.billing.services import facility_today
from apps.clinical.models import Drug
from apps.common.exceptions import AppError
from apps.common.money import money as as_money
from apps.common.money import zero
from apps.ipd.models import AdmissionStatus, IpAdmission
from apps.laboratory.models import LabOrderItem, SampleStatus
from apps.masters.models import Bed
from apps.opd.models import Visit
from apps.pharmacy.services import stock_on_hand

ReportFn = Callable[[Any, dict], dict]


def _tz(facility):
    return ZoneInfo(facility.timezone or "Asia/Kolkata")


def _parse_range(facility, params: dict) -> tuple[datetime, datetime, date, date]:
    today = facility_today(facility)
    date_from = parse_date(str(params.get("date_from") or "")) or today
    date_to = parse_date(str(params.get("date_to") or "")) or today
    if date_to < date_from:
        raise AppError("date_to must be on or after date_from.", code="bad_range")
    start = datetime.combine(date_from, time.min, tzinfo=_tz(facility))
    end = datetime.combine(date_to, time.max, tzinfo=_tz(facility))
    return start, end, date_from, date_to


def _columns_rows(columns: list[str], rows: list[list[Any]], *, meta: dict | None = None) -> dict:
    return {"columns": columns, "rows": rows, "meta": meta or {}, "row_count": len(rows)}


def report_collection_summary(facility, params: dict) -> dict:
    start, end, d0, d1 = _parse_range(facility, params)
    qs = Payment.objects.filter(
        bill__facility=facility,
        created_at__gte=start,
        created_at__lte=end,
    ).exclude(mode=PaymentMode.ADVANCE)
    by_mode = qs.values("mode").annotate(total=Sum("amount"), count=Count("id")).order_by("mode")
    rows = [[r["mode"], str(as_money(r["total"] or 0)), r["count"]] for r in by_mode]
    total = qs.aggregate(s=Sum("amount"))["s"] or zero()
    return _columns_rows(
        ["Mode", "Amount", "Count"],
        rows,
        meta={"date_from": d0.isoformat(), "date_to": d1.isoformat(), "total": str(as_money(total))},
    )


def report_user_collection(facility, params: dict) -> dict:
    start, end, d0, d1 = _parse_range(facility, params)
    user_id = params.get("user_id")
    qs = Payment.objects.filter(
        bill__facility=facility, created_at__gte=start, created_at__lte=end
    ).exclude(mode=PaymentMode.ADVANCE)
    if user_id:
        qs = qs.filter(received_by_id=user_id)
    grouped = (
        qs.values("received_by__username", "mode")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("received_by__username", "mode")
    )
    rows = [
        [r["received_by__username"] or "", r["mode"], str(as_money(r["total"] or 0)), r["count"]]
        for r in grouped
    ]
    return _columns_rows(
        ["User", "Mode", "Amount", "Count"],
        rows,
        meta={"date_from": d0.isoformat(), "date_to": d1.isoformat()},
    )


def report_my_collection(facility, params: dict, *, actor) -> dict:
    params = {**params, "user_id": str(actor.id)}
    return report_user_collection(facility, params)


def report_op_day_collection(facility, params: dict) -> dict:
    start, end, d0, d1 = _parse_range(facility, params)
    qs = Payment.objects.filter(
        bill__facility=facility,
        created_at__gte=start,
        created_at__lte=end,
        bill__lines__source_type__in=["opd", "registration", "consultation", "procedure"],
    ).exclude(mode=PaymentMode.ADVANCE).distinct()
    buckets: dict[str, Decimal] = {}
    for pay in qs.select_related("bill"):
        day = timezone.localtime(pay.created_at, _tz(facility)).date().isoformat()
        buckets[day] = buckets.get(day, zero()) + pay.amount
    rows = [[day, str(amt)] for day, amt in sorted(buckets.items())]
    return _columns_rows(
        ["Date", "Collected"],
        rows,
        meta={"date_from": d0.isoformat(), "date_to": d1.isoformat()},
    )


def report_dues(facility, params: dict) -> dict:
    start, end, d0, d1 = _parse_range(facility, params)
    bills = (
        Bill.objects.filter(facility=facility, created_at__gte=start, created_at__lte=end)
        .select_related("patient")
        .order_by("-created_at")[:500]
    )
    rows = []
    total_due = zero()
    for bill in bills:
        due = bill.due_amount
        if due <= 0:
            continue
        rows.append(
            [
                bill.bill_no,
                bill.patient.uhid,
                bill.patient.full_name,
                str(bill.net_amount),
                str(bill.paid_amount),
                str(due),
                bill.status,
            ]
        )
        total_due += due
    return _columns_rows(
        ["Bill No", "UHID", "Patient", "Net", "Paid", "Due", "Status"],
        rows,
        meta={"date_from": d0.isoformat(), "date_to": d1.isoformat(), "total_due": str(total_due)},
    )


def report_gst_summary(facility, params: dict) -> dict:
    start, end, d0, d1 = _parse_range(facility, params)
    bills = Bill.objects.filter(facility=facility, created_at__gte=start, created_at__lte=end)
    agg = bills.aggregate(
        taxable=Sum("gross_amount"),
        cgst=Sum("cgst_amount"),
        sgst=Sum("sgst_amount"),
        igst=Sum("igst_amount"),
        tax=Sum("tax_amount"),
        net=Sum("net_amount"),
    )
    rows = [
        ["Taxable / Gross", str(as_money(agg["taxable"] or 0))],
        ["CGST", str(as_money(agg["cgst"] or 0))],
        ["SGST", str(as_money(agg["sgst"] or 0))],
        ["IGST", str(as_money(agg["igst"] or 0))],
        ["Total tax", str(as_money(agg["tax"] or 0))],
        ["Net", str(as_money(agg["net"] or 0))],
        ["GST applied bills", str(bills.filter(gst_applied=True).count())],
    ]
    return _columns_rows(
        ["Metric", "Amount"],
        rows,
        meta={"date_from": d0.isoformat(), "date_to": d1.isoformat()},
    )


def report_commission_tds(facility, params: dict) -> dict:
    start, end, d0, d1 = _parse_range(facility, params)
    rows_qs = CommissionEntry.objects.filter(
        facility=facility, created_at__gte=start, created_at__lte=end
    ).select_related("bill")
    rows = [
        [
            c.created_at.date().isoformat(),
            c.bill.bill_no,
            c.party_kind,
            c.party_name,
            str(c.base_amount),
            str(c.commission_amount),
            str(c.tds_amount),
            str(c.net_payable),
        ]
        for c in rows_qs[:500]
    ]
    return _columns_rows(
        ["Date", "Bill", "Party kind", "Party", "Base", "Commission", "TDS", "Net payable"],
        rows,
        meta={"date_from": d0.isoformat(), "date_to": d1.isoformat()},
    )


def report_day_book(facility, params: dict) -> dict:
    on_date = parse_date(str(params.get("date") or params.get("date_from") or "")) or facility_today(
        facility
    )
    book = day_book(facility, on_date=on_date)
    rows = []
    for v in book["vouchers"]:
        for line in v["lines"]:
            rows.append(
                [
                    v["voucher_no"],
                    v["kind"],
                    line["account_code"],
                    line["account_name"],
                    line["debit"],
                    line["credit"],
                    v["narration"],
                ]
            )
    return _columns_rows(
        ["Voucher", "Kind", "Account", "Name", "Debit", "Credit", "Narration"],
        rows,
        meta={"date": book["date"], "total_debit": book["total_debit"], "total_credit": book["total_credit"]},
    )


def report_ledger(facility, params: dict) -> dict:
    account_id = params.get("account_id")
    if not account_id:
        raise AppError("account_id is required for ledger.", code="validation")
    _, _, d0, d1 = _parse_range(facility, params)
    data = ledger(facility, account_id=account_id, date_from=d0, date_to=d1)
    rows = [
        [e["date"], e["voucher_no"], e["narration"], e["debit"], e["credit"], e["balance"]]
        for e in data["entries"]
    ]
    return _columns_rows(
        ["Date", "Voucher", "Narration", "Debit", "Credit", "Balance"],
        rows,
        meta={
            "account": data["account"],
            "opening_balance": data["opening_balance"],
            "closing_balance": data["closing_balance"],
        },
    )


def report_trial_balance(facility, params: dict) -> dict:
    as_of = parse_date(str(params.get("date_to") or params.get("as_of") or "")) or facility_today(
        facility
    )
    data = trial_balance(facility, as_of=as_of)
    rows = [
        [r["account_code"], r["account_name"], r["nature"], r["debit"], r["credit"]]
        for r in data["rows"]
    ]
    return _columns_rows(
        ["Code", "Account", "Nature", "Debit", "Credit"],
        rows,
        meta={
            "as_of": data["as_of"],
            "total_debit": data["total_debit"],
            "total_credit": data["total_credit"],
            "balanced": data["balanced"],
        },
    )


def report_bed_occupancy(facility, params: dict) -> dict:
    beds = Bed.objects.filter(room__ward__facility=facility, is_active=True).select_related(
        "room__ward"
    )
    counts: dict[str, int] = {}
    rows = []
    for bed in beds:
        counts[bed.status] = counts.get(bed.status, 0) + 1
        rows.append([bed.room.ward.name, bed.room.name, bed.code, bed.status])
    return _columns_rows(
        ["Ward", "Room", "Bed", "Status"],
        rows,
        meta={"counts": counts, "total": len(rows)},
    )


def report_pharmacy_low_stock(facility, params: dict) -> dict:
    rows = []
    for drug in Drug.objects.filter(facility=facility, is_active=True):
        qty = stock_on_hand(facility, drug.id)
        if qty < drug.reorder_level:
            rows.append([drug.code, drug.name, str(qty), str(drug.reorder_level)])
    return _columns_rows(["Code", "Drug", "On hand", "Reorder level"], rows, meta={"count": len(rows)})


def report_pending_lab(facility, params: dict) -> dict:
    pending = (
        LabOrderItem.objects.filter(order__facility=facility)
        .exclude(
            status__in=[
                SampleStatus.DISPATCHED,
                SampleStatus.CANCELLED,
            ]
        )
        .select_related("order__patient", "test")
        .order_by("-order__created_at")[:300]
    )
    rows = [
        [
            item.order.lab_no,
            item.order.patient.uhid,
            item.order.patient.full_name,
            item.test.code,
            item.status,
        ]
        for item in pending
    ]
    return _columns_rows(
        ["Lab no", "UHID", "Patient", "Test", "Status"],
        rows,
        meta={"count": len(rows)},
    )


def report_op_consultations(facility, params: dict) -> dict:
    start, end, d0, d1 = _parse_range(facility, params)
    visits = (
        Visit.objects.filter(facility=facility, created_at__gte=start, created_at__lte=end)
        .select_related("patient", "doctor")
        .order_by("-created_at")[:500]
    )
    rows = [
        [
            v.visit_no,
            v.patient.uhid,
            v.patient.full_name,
            v.doctor.name if v.doctor_id else "",
            timezone.localtime(v.created_at, _tz(facility)).date().isoformat(),
        ]
        for v in visits
    ]
    return _columns_rows(
        ["Visit", "UHID", "Patient", "Doctor", "Date"],
        rows,
        meta={"date_from": d0.isoformat(), "date_to": d1.isoformat(), "count": len(rows)},
    )


CATALOG: list[dict] = [
    {
        "code": "collection_summary",
        "name": "Collection summary",
        "category": "Billing",
        "description": "Payments by mode for a date range",
        "parameters_schema": [
            {"name": "date_from", "type": "date"},
            {"name": "date_to", "type": "date"},
        ],
    },
    {
        "code": "user_collection",
        "name": "User collection",
        "category": "Billing",
        "description": "Collections by user and mode",
        "parameters_schema": [
            {"name": "date_from", "type": "date"},
            {"name": "date_to", "type": "date"},
            {"name": "user_id", "type": "uuid", "optional": True},
        ],
    },
    {
        "code": "my_collection",
        "name": "My collection",
        "category": "Admin",
        "description": "Collections posted by the signed-in user",
        "parameters_schema": [{"name": "date_from", "type": "date"}, {"name": "date_to", "type": "date"}],
    },
    {
        "code": "op_day_collection",
        "name": "OP day collection",
        "category": "Out-Patient",
        "description": "Day-wise OP-related collections",
        "parameters_schema": [{"name": "date_from", "type": "date"}, {"name": "date_to", "type": "date"}],
    },
    {
        "code": "dues_report",
        "name": "Due report",
        "category": "Billing",
        "description": "Open patient dues in range",
        "parameters_schema": [{"name": "date_from", "type": "date"}, {"name": "date_to", "type": "date"}],
    },
    {
        "code": "gst_summary",
        "name": "GST summary",
        "category": "Tax",
        "description": "CGST/SGST/IGST totals",
        "parameters_schema": [{"name": "date_from", "type": "date"}, {"name": "date_to", "type": "date"}],
    },
    {
        "code": "commission_tds",
        "name": "OP referral commission & TDS",
        "category": "Tax",
        "description": "Commission entries with TDS",
        "parameters_schema": [{"name": "date_from", "type": "date"}, {"name": "date_to", "type": "date"}],
    },
    {
        "code": "day_book",
        "name": "Day book",
        "category": "Accounts",
        "description": "Accounting vouchers for a day",
        "parameters_schema": [{"name": "date", "type": "date"}],
    },
    {
        "code": "ledger",
        "name": "Account ledger",
        "category": "Accounts",
        "description": "Ledger for one account",
        "parameters_schema": [
            {"name": "account_id", "type": "uuid"},
            {"name": "date_from", "type": "date"},
            {"name": "date_to", "type": "date"},
        ],
    },
    {
        "code": "trial_balance",
        "name": "Trial balance",
        "category": "Accounts",
        "description": "Trial balance as of a date",
        "parameters_schema": [{"name": "as_of", "type": "date"}],
    },
    {
        "code": "bed_occupancy",
        "name": "Bed occupancy",
        "category": "IPD",
        "description": "Current bed board snapshot",
        "parameters_schema": [],
    },
    {
        "code": "pharmacy_low_stock",
        "name": "Pharmacy low stock",
        "category": "Pharmacy",
        "description": "Drugs below reorder level",
        "parameters_schema": [],
    },
    {
        "code": "pending_lab",
        "name": "Pending laboratory",
        "category": "Laboratory",
        "description": "Lab items not yet dispatched",
        "parameters_schema": [],
    },
    {
        "code": "op_consultations",
        "name": "OP consultations",
        "category": "Out-Patient",
        "description": "Visits in a date range",
        "parameters_schema": [{"name": "date_from", "type": "date"}, {"name": "date_to", "type": "date"}],
    },
]


RUNNERS: dict[str, ReportFn] = {
    "collection_summary": report_collection_summary,
    "user_collection": report_user_collection,
    "op_day_collection": report_op_day_collection,
    "dues_report": report_dues,
    "gst_summary": report_gst_summary,
    "commission_tds": report_commission_tds,
    "day_book": report_day_book,
    "ledger": report_ledger,
    "trial_balance": report_trial_balance,
    "bed_occupancy": report_bed_occupancy,
    "pharmacy_low_stock": report_pharmacy_low_stock,
    "pending_lab": report_pending_lab,
    "op_consultations": report_op_consultations,
}


def run_report(code: str, facility, params: dict, *, actor=None) -> dict:
    if code == "my_collection":
        if actor is None:
            raise AppError("Actor required for my_collection.", code="validation")
        result = report_my_collection(facility, params, actor=actor)
    else:
        fn = RUNNERS.get(code)
        if not fn:
            raise AppError(f"Unknown report: {code}", code="not_found")
        result = fn(facility, params)
    result["code"] = code
    return result


def dashboard_snapshot(facility) -> dict:
    today = facility_today(facility)
    start = datetime.combine(today, time.min, tzinfo=_tz(facility))
    end = datetime.combine(today, time.max, tzinfo=_tz(facility))

    opd_count = Visit.objects.filter(facility=facility, created_at__gte=start, created_at__lte=end).count()
    revenue = (
        Payment.objects.filter(bill__facility=facility, created_at__gte=start, created_at__lte=end)
        .exclude(mode=PaymentMode.ADVANCE)
        .aggregate(s=Sum("amount"))["s"]
        or zero()
    )
    beds = Bed.objects.filter(room__ward__facility=facility, is_active=True)
    bed_total = beds.count()
    bed_occupied = beds.filter(status="OCCUPIED").count()
    admitted = IpAdmission.objects.filter(facility=facility, status=AdmissionStatus.ADMITTED).count()
    pending_lab = (
        LabOrderItem.objects.filter(order__facility=facility)
        .exclude(status__in=[SampleStatus.DISPATCHED, SampleStatus.CANCELLED])
        .count()
    )
    low_stock = 0
    for drug in Drug.objects.filter(facility=facility, is_active=True):
        if stock_on_hand(facility, drug.id) < drug.reorder_level:
            low_stock += 1

    # Approximate open dues: scan recent unpaid-ish bills (capped).
    due_total = zero()
    due_count = 0
    for bill in Bill.objects.filter(facility=facility).order_by("-created_at")[:300]:
        due = bill.due_amount
        if due > 0:
            due_total += due
            due_count += 1

    return {
        "as_of": today.isoformat(),
        "opd_count_today": opd_count,
        "revenue_today": str(as_money(revenue)),
        "bed_occupancy": {
            "occupied": bed_occupied,
            "total": bed_total,
            "percent": round((bed_occupied / bed_total * 100), 1) if bed_total else 0,
            "admitted": admitted,
        },
        "pending_lab": pending_lab,
        "low_stock": low_stock,
        "dues": {"count": due_count, "amount": str(due_total)},
    }
