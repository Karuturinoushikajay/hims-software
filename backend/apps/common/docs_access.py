"""Who may read the OpenAPI schema and Swagger UI."""

from __future__ import annotations

from django.conf import settings
from rest_framework.permissions import BasePermission


class DocsAccess(BasePermission):
    """Open while DEBUG is on. Otherwise only signed-in hospital staff."""

    message = "API documentation is restricted to signed-in staff."

    def has_permission(self, request, view) -> bool:
        if settings.DEBUG:
            return True
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_staff or user.is_superuser:
            return True
        return user.memberships.filter(is_active=True, deleted_at__isnull=True).exists()
