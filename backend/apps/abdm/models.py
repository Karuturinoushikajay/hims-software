from __future__ import annotations

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class AbhaLinkStatus(models.TextChoices):
    PENDING = "PENDING", "Pending verification"
    VERIFIED = "VERIFIED", "Verified"
    FAILED = "FAILED", "Failed"
    REVOKED = "REVOKED", "Revoked"


class AbhaLink(UUIDModel, TimeStampedModel):
    """Facility-side ABHA link. Live NHA calls are stubbed until credentials are configured."""

    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="abha_links"
    )
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.CASCADE, related_name="abha_links"
    )
    abha_number = models.CharField(max_length=32)
    status = models.CharField(max_length=16, choices=AbhaLinkStatus.choices, default=AbhaLinkStatus.PENDING)
    verification_ref = models.CharField(max_length=64, blank=True, default="")
    linked_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="abha_links_created"
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    remarks = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "patient", "abha_number"], name="uniq_abha_link_patient"
            ),
        ]


class AbdmConsentStatus(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested"
    GRANTED = "GRANTED", "Granted"
    DENIED = "DENIED", "Denied"
    EXPIRED = "EXPIRED", "Expired"
    REVOKED = "REVOKED", "Revoked"


class AbdmConsent(UUIDModel, TimeStampedModel):
    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="abdm_consents"
    )
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.CASCADE, related_name="abdm_consents"
    )
    purpose = models.CharField(max_length=128)
    status = models.CharField(
        max_length=16, choices=AbdmConsentStatus.choices, default=AbdmConsentStatus.REQUESTED
    )
    artefact_id = models.CharField(max_length=64, blank=True, default="")
    requested_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="abdm_consents_requested"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    remarks = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
