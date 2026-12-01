"""Session authentication that checks CSRF before the user is logged in.

DRF marks APIView csrf_exempt and SessionAuthentication only enforces CSRF
after a session user is already present. Login therefore skipped the check.
"""

from __future__ import annotations

from rest_framework.authentication import SessionAuthentication


class CsrfSessionAuthentication(SessionAuthentication):
    def authenticate(self, request):
        self.enforce_csrf(request)
        user = getattr(request._request, "user", None)
        if not user or not user.is_authenticated:
            return None
        return (user, None)
