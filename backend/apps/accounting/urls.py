from django.urls import path

from apps.accounting.views import (
    AccountView,
    CancelVoucherView,
    DayBookView,
    HeadView,
    LedgerView,
    TallyExportView,
    TrialBalanceView,
    VoucherView,
)

urlpatterns = [
    path("accounting/heads", HeadView.as_view(), name="accounting-heads"),
    path("accounting/accounts", AccountView.as_view(), name="accounting-accounts"),
    path("accounting/vouchers", VoucherView.as_view(), name="accounting-vouchers"),
    path(
        "accounting/vouchers/<uuid:voucher_id>/cancel",
        CancelVoucherView.as_view(),
        name="accounting-voucher-cancel",
    ),
    path("accounting/day-book", DayBookView.as_view(), name="accounting-day-book"),
    path("accounting/ledger", LedgerView.as_view(), name="accounting-ledger"),
    path("accounting/trial-balance", TrialBalanceView.as_view(), name="accounting-trial-balance"),
    path("accounting/tally-export", TallyExportView.as_view(), name="accounting-tally-export"),
]
