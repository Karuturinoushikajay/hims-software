"""Automatic journals for finalized bills, payments, advances, and reversals.

Idempotency keys are stored on the voucher so a retry does not post twice.
Billing users do not need accounting.write; this path is internal.
"""

from __future__ import annotations

from decimal import Decimal

from apps.accounting.models import Voucher, VoucherKind
from apps.accounting.services import create_voucher, seed_chart_of_accounts
from apps.billing.models import PaymentMode
from apps.common.exceptions import AppError
from apps.common.money import money, zero

CASH = "1001"
BANK = "1002"
DUES = "1003"
ADVANCES = "2001"
GST_PAYABLE = "2003"
DOCTOR_PAYABLE = "2004"
DEFAULT_INCOME = "4001"

INCOME_BY_SOURCE = {
    "consultation": "4001",
    "registration": "4001",
    "procedure": "4001",
    "service": "4001",
    "ipd": "4002",
    "pharmacy": "4003",
    "laboratory": "4004",
    "radiology": "4005",
}

BANK_MODES = {
    PaymentMode.CARD,
    PaymentMode.UPI,
    PaymentMode.CHEQUE,
    PaymentMode.TRANSFER,
}


def _cash_or_bank(mode: str) -> str:
    if mode in BANK_MODES:
        return BANK
    return CASH


def _accounts(facility, codes: set[str]) -> dict:
    from apps.accounting.models import Account

    found = {
        row.code: row
        for row in Account.objects.filter(facility=facility, code__in=codes, is_active=True)
    }
    if set(codes) - set(found):
        seed_chart_of_accounts(facility)
        found = {
            row.code: row
            for row in Account.objects.filter(facility=facility, code__in=codes, is_active=True)
        }
    missing = set(codes) - set(found)
    if missing:
        raise AppError(
            f"Chart of accounts is missing {', '.join(sorted(missing))}.",
            code="accounts_missing",
        )
    return found


def _post(*, actor, facility, kind: str, narration: str, key: str, legs: list[tuple[str, Decimal, Decimal]]) -> dict:
    if Voucher.objects.filter(facility=facility, idempotency_key=key).exists():
        return {}
    codes = {code for code, _debit, _credit in legs}
    accounts = _accounts(facility, codes)
    from apps.billing.services import facility_today

    return create_voucher(
        actor=actor,
        facility=facility,
        data={
            "kind": kind,
            "narration": narration[:255],
            "idempotency_key": key,
            "voucher_date": facility_today(facility).isoformat(),
            "lines": [
                {
                    "account_id": str(accounts[code].id),
                    "debit": debit,
                    "credit": credit,
                    "remarks": narration[:255],
                }
                for code, debit, credit in legs
                if debit > 0 or credit > 0
            ],
        },
    )


def bill_credit_split(bill) -> dict[str, Decimal]:
    """Income, doctor payable, and GST credits that add up to the bill net."""
    credits: dict[str, Decimal] = {}
    lines = list(bill.lines.all())
    hospital_discount = money(bill.discount_from_hospital)
    hospital_lines = [line for line in lines if money(line.hospital_share) > 0]
    hospital_total = money(sum((money(line.hospital_share) for line in hospital_lines), Decimal("0")))
    allocated_discount = zero()
    for index, line in enumerate(hospital_lines):
        if index == len(hospital_lines) - 1:
            discount = money(hospital_discount - allocated_discount)
        elif hospital_total == 0:
            discount = zero()
        else:
            discount = money(hospital_discount * money(line.hospital_share) / hospital_total)
            allocated_discount = money(allocated_discount + discount)
        net_hospital = money(money(line.hospital_share) - discount)
        if net_hospital > 0:
            code = INCOME_BY_SOURCE.get(line.source_type, DEFAULT_INCOME)
            credits[code] = money(credits.get(code, zero()) + net_hospital)

    doctor_net = money(
        sum((money(line.doctor_share) for line in lines), Decimal("0")) - money(bill.discount_from_doctor)
    )
    if doctor_net > 0:
        credits[DOCTOR_PAYABLE] = money(credits.get(DOCTOR_PAYABLE, zero()) + doctor_net)
    tax = money(bill.tax_amount)
    if tax > 0:
        credits[GST_PAYABLE] = money(credits.get(GST_PAYABLE, zero()) + tax)

    target = money(bill.net_amount)
    total = money(sum(credits.values(), Decimal("0")))
    diff = money(target - total)
    if diff != 0 and credits:
        code = max(credits, key=lambda item: credits[item])
        adjusted = money(credits[code] + diff)
        if adjusted > 0:
            credits[code] = adjusted
        elif target > 0:
            credits[DEFAULT_INCOME] = target
    elif target > 0 and not credits:
        credits[DEFAULT_INCOME] = target
    return {code: amount for code, amount in credits.items() if amount > 0}


def post_finalized_bill(*, bill, actor) -> None:
    target = money(bill.net_amount)
    if target <= 0:
        return
    credits = bill_credit_split(bill)
    legs: list[tuple[str, Decimal, Decimal]] = [(DUES, target, zero())]
    legs.extend((code, zero(), amount) for code, amount in credits.items())
    _post(
        actor=actor,
        facility=bill.facility,
        kind=VoucherKind.JOURNAL,
        narration=f"Bill {bill.bill_no}",
        key=f"bill:{bill.id}",
        legs=legs,
    )


def post_payment(*, payment, actor) -> None:
    amount = money(payment.amount)
    if amount <= 0:
        return
    if payment.mode == PaymentMode.ADVANCE:
        debit_code = ADVANCES
        kind = VoucherKind.JOURNAL
    else:
        debit_code = _cash_or_bank(payment.mode)
        kind = VoucherKind.RECEIPT
    receipt_no = payment.receipt.receipt_no if payment.receipt_id else ""
    _post(
        actor=actor,
        facility=payment.bill.facility,
        kind=kind,
        narration=f"Receipt {receipt_no} bill {payment.bill.bill_no}",
        key=f"pay:{payment.id}",
        legs=[(debit_code, amount, zero()), (DUES, zero(), amount)],
    )


def post_advance(*, advance, actor) -> None:
    amount = money(advance.amount)
    if amount <= 0:
        return
    _post(
        actor=actor,
        facility=advance.facility,
        kind=VoucherKind.RECEIPT,
        narration=f"Advance {advance.advance_no}",
        key=f"adv:{advance.id}",
        legs=[(_cash_or_bank(advance.mode), amount, zero()), (ADVANCES, zero(), amount)],
    )


def post_advance_refund(*, advance, amount, actor, application_id) -> None:
    amount = money(amount)
    if amount <= 0:
        return
    _post(
        actor=actor,
        facility=advance.facility,
        kind=VoucherKind.PAYMENT,
        narration=f"Advance refund {advance.advance_no}",
        key=f"advref:{application_id}",
        legs=[(ADVANCES, amount, zero()), (_cash_or_bank(advance.mode), zero(), amount)],
    )


def post_refund(*, refund, actor) -> None:
    amount = money(refund.amount)
    if amount <= 0 or refund.status != refund.Status.POSTED:
        return
    _post(
        actor=actor,
        facility=refund.facility,
        kind=VoucherKind.PAYMENT,
        narration=f"Refund {refund.refund_no or refund.id} bill {refund.bill.bill_no}",
        key=f"ref:{refund.id}",
        legs=[(DUES, amount, zero()), (_cash_or_bank(refund.mode), zero(), amount)],
    )


def post_credit_note(*, note, actor) -> None:
    amount = money(note.amount)
    bill = note.bill
    net = money(bill.net_amount)
    if amount <= 0 or net <= 0:
        return
    split = bill_credit_split(bill)
    items = list(split.items())
    debits: dict[str, Decimal] = {}
    allocated = zero()
    for index, (code, part) in enumerate(items):
        if index == len(items) - 1:
            share = money(amount - allocated)
        else:
            share = money(amount * part / net)
            allocated = money(allocated + share)
        if share > 0:
            debits[code] = money(debits.get(code, zero()) + share)
    if not debits:
        debits[DEFAULT_INCOME] = amount
    legs: list[tuple[str, Decimal, Decimal]] = [(code, share, zero()) for code, share in debits.items()]
    legs.append((DUES, zero(), amount))
    _post(
        actor=actor,
        facility=note.facility,
        kind=VoucherKind.JOURNAL,
        narration=f"Credit note {note.credit_note_no} bill {bill.bill_no}",
        key=f"cn:{note.id}",
        legs=legs,
    )
