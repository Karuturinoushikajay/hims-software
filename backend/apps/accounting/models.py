from __future__ import annotations

from decimal import Decimal

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class AccountNature(models.TextChoices):
    ASSET = "ASSET", "Asset"
    LIABILITY = "LIABILITY", "Liability"
    INCOME = "INCOME", "Income"
    EXPENSE = "EXPENSE", "Expense"


class AccountHead(UUIDModel, TimeStampedModel):
    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.CASCADE, related_name="account_heads"
    )
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=128)
    nature = models.CharField(max_length=16, choices=AccountNature.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "code"], name="uniq_account_head_code"),
        ]


class Account(UUIDModel, TimeStampedModel):
    """Sub-head / ledger account under a head."""

    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.CASCADE, related_name="accounts"
    )
    head = models.ForeignKey(AccountHead, on_delete=models.PROTECT, related_name="accounts")
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "code"], name="uniq_account_code"),
        ]


class VoucherKind(models.TextChoices):
    RECEIPT = "RECEIPT", "Receipt"
    PAYMENT = "PAYMENT", "Payment"
    JOURNAL = "JOURNAL", "Journal"
    CONTRA = "CONTRA", "Contra"


class Voucher(UUIDModel, TimeStampedModel):
    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="vouchers"
    )
    voucher_no = models.CharField(max_length=64)
    kind = models.CharField(max_length=16, choices=VoucherKind.choices, default=VoucherKind.JOURNAL)
    voucher_date = models.DateField()
    narration = models.CharField(max_length=255, blank=True, default="")
    posted_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="vouchers_posted"
    )
    idempotency_key = models.CharField(max_length=64, blank=True, default="")
    is_cancelled = models.BooleanField(default=False)
    cancel_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-voucher_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "voucher_no"], name="uniq_voucher_no"),
            models.UniqueConstraint(
                fields=["facility", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uniq_voucher_idempotency",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding and not kwargs.get("update_fields"):
            raise RuntimeError("Posted vouchers are append-only; cancel instead.")
        return super().save(*args, **kwargs)


class VoucherLine(UUIDModel, TimeStampedModel):
    voucher = models.ForeignKey(Voucher, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="voucher_lines")
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    remarks = models.CharField(max_length=255, blank=True, default="")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Voucher lines are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Voucher lines cannot be deleted.")
