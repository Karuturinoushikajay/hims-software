from __future__ import annotations

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class DemoInfoView(APIView):
    """Public demo metadata for the login banner (no secrets beyond intentional demo password)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        demo = bool(getattr(settings, "DEMO_MODE", False))
        payload = {
            "demo_mode": demo,
            "message": (
                "Demo / sample data only — not for clinical use. "
                "Do not enter real patient information."
            ),
        }
        if demo:
            payload["hint_users"] = [
                "receptionist",
                "doctor",
                "cashier",
                "accountant",
                "facadmin",
            ]
            # Intentionally exposed only when DEMO_MODE is on (client walkthroughs).
            payload["demo_password"] = settings.DEMO_SEED_PASSWORD or None
        return Response(payload)
