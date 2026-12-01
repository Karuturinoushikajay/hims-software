import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.accounting.models import Account, Voucher
from apps.reports.models import ReportDefinition


def _login(username="accountant"):
    client = APIClient()
    res = client.post(
        "/api/v1/auth/login",
        {"username": username, "password": settings.DEMO_SEED_PASSWORD},
        format="json",
    )
    assert res.status_code == 200, res.data
    return client


@pytest.mark.django_db
def test_chart_voucher_ledger_trial_and_tally(seeded_db):
    client = _login()
    accounts = client.get("/api/v1/accounting/accounts")
    assert accounts.status_code == 200, accounts.data
    assert len(accounts.data) >= 4
    by_code = {a["code"]: a for a in accounts.data}
    cash = by_code["1001"]
    income = by_code["4001"]

    voucher = client.post(
        "/api/v1/accounting/vouchers",
        {
            "kind": "RECEIPT",
            "narration": "OP cash collection",
            "idempotency_key": "phase9-vch-1",
            "lines": [
                {"account_id": cash["id"], "debit": "500.00", "credit": "0"},
                {"account_id": income["id"], "debit": "0", "credit": "500.00"},
            ],
        },
        format="json",
    )
    assert voucher.status_code == 201, voucher.data
    assert voucher.data["total_debit"] == "500.00"
    assert Voucher.objects.filter(voucher_no=voucher.data["voucher_no"]).exists()

    again = client.post(
        "/api/v1/accounting/vouchers",
        {
            "kind": "RECEIPT",
            "narration": "OP cash collection",
            "idempotency_key": "phase9-vch-1",
            "lines": [
                {"account_id": cash["id"], "debit": "500.00", "credit": "0"},
                {"account_id": income["id"], "debit": "0", "credit": "500.00"},
            ],
        },
        format="json",
    )
    assert again.status_code == 201
    assert again.data["id"] == voucher.data["id"]

    unbalanced = client.post(
        "/api/v1/accounting/vouchers",
        {
            "kind": "JOURNAL",
            "lines": [
                {"account_id": cash["id"], "debit": "100.00", "credit": "0"},
                {"account_id": income["id"], "debit": "0", "credit": "50.00"},
            ],
        },
        format="json",
    )
    assert unbalanced.status_code == 400

    day = client.get("/api/v1/accounting/day-book")
    assert day.status_code == 200
    assert day.data["total_debit"] == "500.00"

    ledger = client.get(f"/api/v1/accounting/ledger?account_id={cash['id']}")
    assert ledger.status_code == 200
    assert ledger.data["closing_balance"] == "500.00"

    trial = client.get("/api/v1/accounting/trial-balance")
    assert trial.status_code == 200
    assert trial.data["balanced"] is True
    assert trial.data["total_debit"] == trial.data["total_credit"]

    tally = client.get("/api/v1/accounting/tally-export")
    assert tally.status_code == 200
    assert "1001" in tally.content.decode()


@pytest.mark.django_db
def test_reports_dashboard_and_exports(seeded_db):
    client = _login()
    assert ReportDefinition.objects.count() >= 10

    catalog = client.get("/api/v1/reports/catalog")
    assert catalog.status_code == 200
    codes = {r["code"] for r in catalog.data}
    assert "collection_summary" in codes
    assert "trial_balance" in codes

    dash = client.get("/api/v1/dashboard")
    assert dash.status_code == 200
    assert "revenue_today" in dash.data
    assert "bed_occupancy" in dash.data
    assert "pending_lab" in dash.data
    assert "low_stock" in dash.data
    assert "dues" in dash.data

    run = client.post(
        "/api/v1/reports/run/collection_summary",
        {"params": {}, "format": "json"},
        format="json",
    )
    assert run.status_code == 200, run.data
    assert "columns" in run.data
    assert "rows" in run.data

    csv_res = client.post(
        "/api/v1/reports/run/bed_occupancy",
        {"format": "csv"},
        format="json",
    )
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res["Content-Type"]

    pdf_res = client.post(
        "/api/v1/reports/run/gst_summary",
        {"format": "pdf"},
        format="json",
    )
    assert pdf_res.status_code == 200
    assert pdf_res["Content-Type"] == "application/pdf"
    assert pdf_res.content[:4] == b"%PDF"

    denied = _login("doctor")
    blocked = denied.get("/api/v1/dashboard")
    assert blocked.status_code == 403


@pytest.mark.django_db
def test_seeded_accounts_exist(seeded_db):
    assert Account.objects.filter(code="1001").exists()
    assert Account.objects.filter(code="4001").exists()
