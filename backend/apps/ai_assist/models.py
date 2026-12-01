from __future__ import annotations

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class SuggestionKind(models.TextChoices):
    NOTE_SUMMARY = "NOTE_SUMMARY", "Clinical note summary"
    ICD_CODING = "ICD_CODING", "ICD coding suggestion"


class SuggestionStatus(models.TextChoices):
    PENDING_REVIEW = "PENDING_REVIEW", "Pending human review"
    ACCEPTED = "ACCEPTED", "Accepted"
    REJECTED = "REJECTED", "Rejected"


class AiSuggestion(UUIDModel, TimeStampedModel):
    """AI output that must be reviewed before it can change clinical records."""

    facility = models.ForeignKey(
        "organizations.Facility", on_delete=models.PROTECT, related_name="ai_suggestions"
    )
    visit = models.ForeignKey(
        "opd.Visit", on_delete=models.CASCADE, related_name="ai_suggestions"
    )
    kind = models.CharField(max_length=32, choices=SuggestionKind.choices)
    status = models.CharField(
        max_length=16, choices=SuggestionStatus.choices, default=SuggestionStatus.PENDING_REVIEW
    )
    input_snapshot = models.JSONField(default=dict, blank=True)
    suggestion = models.JSONField(default=dict, blank=True)
    model_name = models.CharField(max_length=64, default="rules-v1")
    requested_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="ai_suggestions_requested"
    )
    reviewed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ai_suggestions_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
