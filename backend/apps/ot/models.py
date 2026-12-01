from __future__ import annotations

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class OtTheatre(UUIDModel, TimeStampedModel):
    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.CASCADE, related_name="ot_theatres"
    )
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "code"], name="uniq_ot_theatre_code"),
        ]


class OtCaseStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Scheduled"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    COMPLETED = "COMPLETED", "Completed"
    CANCELLED = "CANCELLED", "Cancelled"


class OtCase(UUIDModel, TimeStampedModel):
    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="ot_cases"
    )
    ot_no = models.CharField(max_length=64)
    theatre = models.ForeignKey(OtTheatre, on_delete=models.PROTECT, related_name="cases")
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="ot_cases")
    admission = models.ForeignKey(
        "ipd.IpAdmission",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ot_cases",
    )
    surgeon = models.ForeignKey(
        "masters.Doctor", on_delete=models.PROTECT, related_name="ot_cases_as_surgeon"
    )
    procedure = models.ForeignKey(
        "masters.Procedure",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ot_cases",
    )
    procedure_name = models.CharField(max_length=255, blank=True, default="")
    scheduled_start = models.DateTimeField()
    scheduled_end = models.DateTimeField()
    status = models.CharField(max_length=16, choices=OtCaseStatus.choices, default=OtCaseStatus.SCHEDULED)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="ot_cases_created"
    )
    idempotency_key = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["scheduled_start"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "ot_no"], name="uniq_ot_case_no"),
            models.UniqueConstraint(
                fields=["facility", "idempotency_key"],
                condition=~models.Q(idempotency_key=""),
                name="uniq_ot_case_idempotency",
            ),
        ]


class IcuChartEntry(UUIDModel, TimeStampedModel):
    """Append-only ICU chart row against an admission."""

    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="icu_chart_entries"
    )
    admission = models.ForeignKey(
        "ipd.IpAdmission", on_delete=models.CASCADE, related_name="icu_chart_entries"
    )
    recorded_at = models.DateTimeField()
    recorded_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="icu_chart_entries"
    )
    pulse = models.PositiveSmallIntegerField(null=True, blank=True)
    bp_systolic = models.PositiveSmallIntegerField(null=True, blank=True)
    bp_diastolic = models.PositiveSmallIntegerField(null=True, blank=True)
    spo2 = models.PositiveSmallIntegerField(null=True, blank=True)
    temperature_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    ventilator = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-recorded_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("ICU chart entries are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("ICU chart entries cannot be deleted.")
