from __future__ import annotations

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class ReportDefinition(UUIDModel, TimeStampedModel):
    """Catalog entry for a runnable operational or accounting report."""

    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    category = models.CharField(max_length=64)
    description = models.CharField(max_length=255, blank=True, default="")
    parameters_schema = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]
