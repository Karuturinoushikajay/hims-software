from __future__ import annotations

from decimal import Decimal

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class PreAuthStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"


class ClaimStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    SETTLED = "SETTLED", "Settled"
    CANCELLED = "CANCELLED", "Cancelled"


class InsurancePreAuth(UUIDModel, TimeStampedModel):
    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="insurance_preauths"
    )
    preauth_no = models.CharField(max_length=64)
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.PROTECT, related_name="insurance_preauths"
    )
    party = models.ForeignKey(
        "masters.OrganizationParty", on_delete=models.PROTECT, related_name="insurance_preauths"
    )
    visit = models.ForeignKey(
        "opd.Visit", on_delete=models.SET_NULL, null=True, blank=True, related_name="insurance_preauths"
    )
    admission = models.ForeignKey(
        "ipd.IpAdmission",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="insurance_preauths",
    )
    policy_number = models.CharField(max_length=64, blank=True, default="")
    member_id = models.CharField(max_length=64, blank=True, default="")
    requested_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=16, choices=PreAuthStatus.choices, default=PreAuthStatus.DRAFT)
    diagnosis = models.CharField(max_length=255, blank=True, default="")
    remarks = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="insurance_preauths_created"
    )
    decided_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="insurance_preauths_decided",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "preauth_no"], name="uniq_preauth_no"),
            models.UniqueConstraint(
                fields=["facility", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uniq_preauth_idempotency",
            ),
        ]


class InsuranceClaim(UUIDModel, TimeStampedModel):
    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="insurance_claims"
    )
    claim_no = models.CharField(max_length=64)
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.PROTECT, related_name="insurance_claims"
    )
    party = models.ForeignKey(
        "masters.OrganizationParty", on_delete=models.PROTECT, related_name="insurance_claims"
    )
    preauth = models.ForeignKey(
        InsurancePreAuth,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="claims",
    )
    bill = models.ForeignKey(
        "billing.Bill", on_delete=models.SET_NULL, null=True, blank=True, related_name="insurance_claims"
    )
    claimed_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    settled_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=16, choices=ClaimStatus.choices, default=ClaimStatus.DRAFT)
    remarks = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="insurance_claims_created"
    )
    decided_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="insurance_claims_decided",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "claim_no"], name="uniq_claim_no"),
            models.UniqueConstraint(
                fields=["facility", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uniq_claim_idempotency",
            ),
        ]
