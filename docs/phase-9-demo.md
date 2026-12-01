# Phase 9 demo — Accounting, reports, dashboards

Sign in as `accountant` (password from `DEMO_SEED_PASSWORD`, demo default `ChangeMeDemo!2026`).

1. Open **Dashboard**. Confirm OPD count, revenue today, bed occupancy, pending lab, low stock, and dues cards.
2. Open **Accounts**. Chart of accounts is seeded (Cash, Bank, OP Consultation, etc.). Post a balanced voucher: debit Cash, credit OP Consultation, amount `500`. Trial balance should stay balanced. Download **Tally CSV**.
3. Open **Reports**. Run **Collection summary** for today, then export **Excel/CSV** and **PDF**. Try **Bed occupancy**, **GST summary**, and **Trial balance**.
4. Facility admin and manager also see dashboard/reports; doctor is denied dashboard (`403`).

Assumptions: Excel export is CSV (opens in Excel). Full Indus Appendix D catalog is represented by a curated executable set covering billing, OP, tax, accounts, IPD, pharmacy, and lab — not one screen per legacy report name.
