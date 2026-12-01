"""Serve the Vite SPA index for non-API routes (same-origin demo hosting)."""

from __future__ import annotations

from django.conf import settings
from django.http import FileResponse, Http404
from django.views import View


class SpaIndexView(View):
    def get(self, request, *_args, **_kwargs):
        dist = getattr(settings, "FRONTEND_DIST", None)
        if not dist:
            raise Http404("Frontend build not configured.")
        index = dist / "index.html"
        if not index.exists():
            raise Http404("Frontend build missing. Run npm run build or deploy the Docker image.")
        return FileResponse(index.open("rb"), content_type="text/html")
