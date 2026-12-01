"""Chart of accounts, double-entry vouchers, day book, ledger, trial balance, Tally export."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO

from django.db import transaction
from django.db.models import Sum
from django.utils.dateparse import parse_date

from apps.accounting.models import (
    Account,
    AccountHead,
    AccountNature,
    Voucher,
    VoucherKind,
    VoucherLine,
)
from apps.accounts.permissions import require_permission
from apps.audit.services import record_audit
from apps.billing.services import facility_today
from apps.common.exceptions import AppError
from apps.common.money import money as as_money
from apps.common.money import zero
from apps.numbering.models import DocumentType
from apps.numbering.services import allocate


def _dec(value, field="amount") -> Decimal:
    try:
        return as_money(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise AppError(f"Invalid {field}.", code="bad_amount") from exc


def head_payload(row: AccountHead) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "name": row.name,
        "nature": row.nature,
        "is_active": row.is_active,
    }


def account_payload(row: Account) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "name": row.name,
        "head_id": str(row.head_id),
        "head_code": row.head.code,
        "head_name": row.head.name,
        "nature": row.head.nature,
        "is_active": row.is_active,
    }


def voucher_payload(row: Voucher) -> dict:
    lines = [
        {
            "id": str(line.id),
            "account_id": str(line.account_id),
            "account_code": line.account.code,
            "account_name": line.account.name,
            "debit": str(line.debit),
            "credit": str(line.credit),
            "remarks": line.remarks,
        }
        for line in row.lines.select_related("account").all()
    ]
    debit = sum((as_money(x["debit"]) for x in lines), zero())
    credit = sum((as_money(x["credit"]) for x in lines), zero())
    return {
        "id": str(row.id),
        "voucher_no": row.voucher_no,
        "kind": row.kind,
        "voucher_date": row.voucher_date.isoformat(),
        "narration": row.narration,
        "is_cancelled": row.is_cancelled,
        "cancel_reason": row.cancel_reason,
        "posted_by": row.posted_by.get_username(),
        "lines": lines,
        "total_debit": str(debit),
        "total_credit": str(credit),
    }


def list_heads(facility) -> list[dict]:
    return [head_payload(h) for h in AccountHead.objects.filter(facility=facility)]


def list_accounts(facility, *, active_only: bool = True) -> list[dict]:
    qs = Account.objects.filter(facility=facility).select_related("head")
    if active_only:
        qs = qs.filter(is_active=True, head__is_active=True)
    return [account_payload(a) for a in qs]


@transaction.atomic
def create_head(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "accounting.write")
    code = str(data.get("code") or "").strip().upper()
    name = str(data.get("name") or "").strip()
    nature = str(data.get("nature") or "").strip().upper()
    if not code or not name:
        raise AppError("code and name are required.", code="validation")
    if nature not in AccountNature.values:
        raise AppError("Invalid account nature.", code="bad_nature")
    if AccountHead.objects.filter(facility=facility, code=code).exists():
        raise AppError("Account head code already exists.", code="duplicate")
    row = AccountHead.objects.create(facility=facility, code=code, name=name, nature=nature)
    record_audit(
        actor=actor,
        facility=facility,
        action="accounting.head.create",
        entity_type="AccountHead",
        entity_id=str(row.id),
        after=head_payload(row),
        request=request,
    )
    return head_payload(row)


@transaction.atomic
def create_account(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "accounting.write")
    code = str(data.get("code") or "").strip().upper()
    name = str(data.get("name") or "").strip()
    head_id = data.get("head_id")
    if not code or not name or not head_id:
        raise AppError("code, name, and head_id are required.", code="validation")
    try:
        head = AccountHead.objects.get(id=head_id, facility=facility, is_active=True)
    except AccountHead.DoesNotExist as exc:
        raise AppError("Account head not found.", code="not_found") from exc
    if Account.objects.filter(facility=facility, code=code).exists():
        raise AppError("Account code already exists.", code="duplicate")
    row = Account.objects.create(facility=facility, head=head, code=code, name=name)
    record_audit(
        actor=actor,
        facility=facility,
        action="accounting.account.create",
        entity_type="Account",
        entity_id=str(row.id),
        after=account_payload(row),
        request=request,
    )
    return account_payload(row)


@transaction.atomic
def post_voucher(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "accounting.write")
    return create_voucher(actor=actor, facility=facility, data=data, request=request)


@transaction.atomic
def create_voucher(*, actor, facility, data, request=None) -> dict:
    """Post a balanced voucher. Callers enforce their own permission."""
    key = str(data.get("idempotency_key") or "").strip()
    if key:
        existing = Voucher.objects.filter(facility=facility, idempotency_key=key).first()
        if existing:
            return voucher_payload(existing)

    kind = str(data.get("kind") or VoucherKind.JOURNAL).strip().upper()
    if kind not in VoucherKind.values:
        raise AppError("Invalid voucher kind.", code="bad_kind")
    voucher_date = parse_date(str(data.get("voucher_date") or "")) or facility_today(facility)
    narration = str(data.get("narration") or "").strip()
    raw_lines = data.get("lines") or []
    if not isinstance(raw_lines, list) or len(raw_lines) < 2:
        raise AppError("At least two voucher lines are required.", code="validation")

    prepared: list[tuple[Account, Decimal, Decimal, str]] = []
    total_debit = zero()
    total_credit = zero()
    for raw in raw_lines:
        account_id = raw.get("account_id")
        debit = _dec(raw.get("debit") or 0, "debit")
        credit = _dec(raw.get("credit") or 0, "credit")
        if debit < 0 or credit < 0:
            raise AppError("Debit and credit must be non-negative.", code="bad_amount")
        if (debit > 0 and credit > 0) or (debit == 0 and credit == 0):
            raise AppError("Each line needs either debit or credit, not both or neither.", code="bad_line")
        try:
            account = Account.objects.select_related("head").get(
                id=account_id, facility=facility, is_active=True
            )
        except Account.DoesNotExist as exc:
            raise AppError("Account not found.", code="not_found") from exc
        prepared.append((account, debit, credit, str(raw.get("remarks") or "").strip()))
        total_debit += debit
        total_credit += credit

    if total_debit != total_credit or total_debit <= 0:
        raise AppError("Voucher must be balanced with a positive total.", code="unbalanced")

    voucher_no = allocate(
        document_type=DocumentType.VCH, facility=facility, on_date=voucher_date
    )
    voucher = Voucher.objects.create(
        facility=facility,
        voucher_no=voucher_no,
        kind=kind,
        voucher_date=voucher_date,
        narration=narration,
        posted_by=actor,
        idempotency_key=key,
    )
    for account, debit, credit, remarks in prepared:
        VoucherLine.objects.create(
            voucher=voucher, account=account, debit=debit, credit=credit, remarks=remarks
        )
    record_audit(
        actor=actor,
        facility=facility,
        action="accounting.voucher.post",
        entity_type="Voucher",
        entity_id=str(voucher.id),
        after=voucher_payload(voucher),
        request=request,
    )
    return voucher_payload(voucher)


@transaction.atomic
def cancel_voucher(*, actor, facility, voucher_id, reason: str, request=None) -> dict:
    require_permission(actor, facility, "accounting.write")
    try:
        voucher = Voucher.objects.get(id=voucher_id, facility=facility)
    except Voucher.DoesNotExist as exc:
        raise AppError("Voucher not found.", code="not_found") from exc
    if voucher.is_cancelled:
        raise AppError("Voucher already cancelled.", code="already_cancelled")
    reason = (reason or "").strip()
    if not reason:
        raise AppError("Cancel reason is required.", code="validation")
    voucher.is_cancelled = True
    voucher.cancel_reason = reason
    voucher.save(update_fields=["is_cancelled", "cancel_reason", "updated_at"])
    record_audit(
        actor=actor,
        facility=facility,
        action="accounting.voucher.cancel",
        entity_type="Voucher",
        entity_id=str(voucher.id),
        after={"cancel_reason": reason},
        request=request,
    )
    return voucher_payload(voucher)


def list_vouchers(facility, *, date_from: date | None = None, date_to: date | None = None) -> list[dict]:
    qs = Voucher.objects.filter(facility=facility, is_cancelled=False).select_related("posted_by")
    if date_from:
        qs = qs.filter(voucher_date__gte=date_from)
    if date_to:
        qs = qs.filter(voucher_date__lte=date_to)
    return [voucher_payload(v) for v in qs[:200]]


def day_book(facility, *, on_date: date) -> dict:
    vouchers = (
        Voucher.objects.filter(facility=facility, voucher_date=on_date, is_cancelled=False)
        .select_related("posted_by")
        .prefetch_related("lines__account")
    )
    rows = [voucher_payload(v) for v in vouchers]
    debit = sum((as_money(r["total_debit"]) for r in rows), zero())
    credit = sum((as_money(r["total_credit"]) for r in rows), zero())
    return {
        "date": on_date.isoformat(),
        "vouchers": rows,
        "total_debit": str(debit),
        "total_credit": str(credit),
    }


def ledger(
    facility,
    *,
    account_id,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    try:
        account = Account.objects.select_related("head").get(id=account_id, facility=facility)
    except Account.DoesNotExist as exc:
        raise AppError("Account not found.", code="not_found") from exc

    lines = VoucherLine.objects.filter(
        voucher__facility=facility,
        voucher__is_cancelled=False,
        account=account,
    ).select_related("voucher")
    if date_from:
        lines = lines.filter(voucher__voucher_date__gte=date_from)
    if date_to:
        lines = lines.filter(voucher__voucher_date__lte=date_to)
    lines = lines.order_by("voucher__voucher_date", "voucher__created_at")

    opening_q = VoucherLine.objects.filter(
        voucher__facility=facility, voucher__is_cancelled=False, account=account
    )
    if date_from:
        opening_q = opening_q.filter(voucher__voucher_date__lt=date_from)
    else:
        opening_q = opening_q.none()
    opening = opening_q.aggregate(d=Sum("debit"), c=Sum("credit"))
    opening_bal = as_money(opening["d"] or 0) - as_money(opening["c"] or 0)

    entries = []
    running = opening_bal
    for line in lines:
        running = running + line.debit - line.credit
        entries.append(
            {
                "date": line.voucher.voucher_date.isoformat(),
                "voucher_no": line.voucher.voucher_no,
                "kind": line.voucher.kind,
                "narration": line.voucher.narration or line.remarks,
                "debit": str(line.debit),
                "credit": str(line.credit),
                "balance": str(running),
            }
        )
    return {
        "account": account_payload(account),
        "opening_balance": str(opening_bal),
        "closing_balance": str(running),
        "entries": entries,
    }


def trial_balance(facility, *, as_of: date | None = None) -> dict:
    as_of = as_of or facility_today(facility)
    totals = (
        VoucherLine.objects.filter(
            voucher__facility=facility,
            voucher__is_cancelled=False,
            voucher__voucher_date__lte=as_of,
        )
        .values("account_id", "account__code", "account__name", "account__head__nature")
        .annotate(debit=Sum("debit"), credit=Sum("credit"))
        .order_by("account__code")
    )
    rows = []
    total_debit = zero()
    total_credit = zero()
    for row in totals:
        debit = as_money(row["debit"] or 0)
        credit = as_money(row["credit"] or 0)
        net = debit - credit
        if net > 0:
            d, c = net, zero()
        elif net < 0:
            d, c = zero(), -net
        else:
            d, c = zero(), zero()
        if d == 0 and c == 0:
            continue
        rows.append(
            {
                "account_id": str(row["account_id"]),
                "account_code": row["account__code"],
                "account_name": row["account__name"],
                "nature": row["account__head__nature"],
                "debit": str(d),
                "credit": str(c),
            }
        )
        total_debit += d
        total_credit += c
    return {
        "as_of": as_of.isoformat(),
        "rows": rows,
        "total_debit": str(total_debit),
        "total_credit": str(total_credit),
        "balanced": total_debit == total_credit,
    }


def tally_export_csv(facility, *, date_from: date | None = None, date_to: date | None = None) -> str:
    """Simple Tally-friendly voucher CSV (Date, Voucher No, Account, Debit, Credit, Narration)."""
    qs = VoucherLine.objects.filter(
        voucher__facility=facility, voucher__is_cancelled=False
    ).select_related("voucher", "account")
    if date_from:
        qs = qs.filter(voucher__voucher_date__gte=date_from)
    if date_to:
        qs = qs.filter(voucher__voucher_date__lte=date_to)
    qs = qs.order_by("voucher__voucher_date", "voucher__voucher_no")
    buf = StringIO()
    buf.write("Date,Voucher No,Kind,Account Code,Account Name,Debit,Credit,Narration\n")
    for line in qs:
        v = line.voucher
        buf.write(
            f"{v.voucher_date.isoformat()},{v.voucher_no},{v.kind},{line.account.code},"
            f"\"{line.account.name}\",{line.debit},{line.credit},\"{v.narration}\"\n"
        )
    return buf.getvalue()


DEFAULT_CHART = [
    ("1000", "Current Assets", AccountNature.ASSET, [("1001", "Cash"), ("1002", "Bank"), ("1003", "Patient Dues")]),
    (
        "2000",
        "Current Liabilities",
        AccountNature.LIABILITY,
        [
            ("2001", "Patient Advances"),
            ("2002", "TDS Payable"),
            ("2003", "GST Payable"),
            ("2004", "Doctor Fees Payable"),
        ],
    ),
    ("4000", "Hospital Income", AccountNature.INCOME, [("4001", "OP Consultation"), ("4002", "IP Charges"), ("4003", "Pharmacy Sales"), ("4004", "Lab Income"), ("4005", "Radiology Income")]),
    ("5000", "Hospital Expenses", AccountNature.EXPENSE, [("5001", "Salaries"), ("5002", "Consumables"), ("5003", "Utilities"), ("5004", "Misc Expense")]),
]


def seed_chart_of_accounts(facility) -> None:
    for head_code, head_name, nature, accounts in DEFAULT_CHART:
        head, _ = AccountHead.objects.update_or_create(
            facility=facility,
            code=head_code,
            defaults={"name": head_name, "nature": nature, "is_active": True},
        )
        for code, name in accounts:
            Account.objects.update_or_create(
                facility=facility,
                code=code,
                defaults={"head": head, "name": name, "is_active": True},
            )
