from decimal import Decimal

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.accounting.models import Voucher, VoucherLine
from apps.accounting.services import trial_balance
from apps.billing.models import Payment
from apps.organizations.models import Facility


def _login(username):
    client = APIClient()
    res = client.post(
        "/api/v1/auth/login",
        {"username": username, "password": settings.DEMO_SEED_PASSWORD},
        format="json",
    )
    assert res.status_code == 200, res.data
    return client


def _patient(mobile):
    desk = _login("receptionist")
    created = desk.post(
        "/api/v1/patients/register",
        {"first_name": "Ledger", "gender": "F", "mobile": mobile, "age_years": 30},
        format="json",
    )
    assert created.status_code == 201, created.data
    return created.data["id"]


def _totals(voucher: Voucher) -> tuple[Decimal, Decimal]:
    lines = VoucherLine.objects.filter(voucher=voucher)
    debit = sum((line.debit for line in lines), Decimal("0"))
    credit = sum((line.credit for line in lines), Decimal("0"))
    return debit, credit


@pytest.mark.django_db
def test_finalized_bill_and_payment_post_once(seeded_db):
    patient_id = _patient("9811199001")
    client = _login("cashier")
    payload = {
        "patient_id": patient_id,
        "description": "Dressing",
        "amount": "100.00",
        "hospital_share": "100.00",
        "doctor_share": "0.00",
        "paid_amount": "40.00",
        "mode": "CASH",
    }
    first = client.post(
        "/api/v1/billing/charges",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="acct-charge-1",
    )
    assert first.status_code == 201, first.data
    again = client.post(
        "/api/v1/billing/charges",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="acct-charge-1",
    )
    assert again.status_code == 201
    assert again.data["id"] == first.data["id"]

    bill_id = first.data["id"]
    bill_voucher = Voucher.objects.get(idempotency_key=f"bill:{bill_id}")
    assert _totals(bill_voucher) == (Decimal("100.00"), Decimal("100.00"))
    assert bill_voucher.lines.filter(account__code="1003", debit=Decimal("100.00")).exists()
    assert bill_voucher.lines.filter(account__code="4001", credit=Decimal("100.00")).exists()

    payment = Payment.objects.get(bill_id=bill_id)
    assert Voucher.objects.filter(idempotency_key=f"pay:{payment.id}").count() == 1

    collected = client.post(
        "/api/v1/billing/collect",
        {"bill_id": bill_id, "amount": "60.00", "mode": "UPI"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="acct-collect-1",
    )
    assert collected.status_code == 200, collected.data
    replay = client.post(
        "/api/v1/billing/collect",
        {"bill_id": bill_id, "amount": "60.00", "mode": "UPI"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="acct-collect-1",
    )
    assert replay.status_code == 200
    assert Payment.objects.filter(bill_id=bill_id).count() == 2
    assert Voucher.objects.filter(idempotency_key__startswith="pay:").count() >= 2

    facility = Facility.objects.get(code="DMSH")
    trial = trial_balance(facility)
    assert trial["balanced"] is True
    assert trial["total_debit"] == trial["total_credit"]


@pytest.mark.django_db
def test_doctor_share_bill_credits_payable_without_a_payment(seeded_db):
    patient_id = _patient("9811199002")
    client = _login("cashier")
    bill = client.post(
        "/api/v1/billing/charges",
        {
            "patient_id": patient_id,
            "description": "Consult share",
            "amount": "500.00",
            "hospital_share": "300.00",
            "doctor_share": "200.00",
            "paid_amount": "0.00",
            "mode": "CASH",
        },
        format="json",
    )
    assert bill.status_code == 201, bill.data
    voucher = Voucher.objects.get(idempotency_key=f"bill:{bill.data['id']}")
    assert _totals(voucher) == (Decimal("500.00"), Decimal("500.00"))
    assert voucher.lines.filter(account__code="4001", credit=Decimal("300.00")).exists()
    assert voucher.lines.filter(account__code="2004", credit=Decimal("200.00")).exists()
    assert Payment.objects.filter(bill_id=bill.data["id"]).count() == 0
    assert Voucher.objects.filter(idempotency_key=f"bill:{bill.data['id']}").count() == 1
