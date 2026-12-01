from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.common.spa import SpaIndexView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/v1/", include("apps.common.urls")),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.organizations.urls")),
    path("api/v1/", include("apps.audit.urls")),
    path("api/v1/", include("apps.numbering.urls")),
    path("api/v1/", include("apps.patients.urls")),
    path("api/v1/", include("apps.opd.urls")),
    path("api/v1/", include("apps.billing.urls")),
    path("api/v1/", include("apps.masters.urls")),
    path("api/v1/", include("apps.clinical.urls")),
    path("api/v1/", include("apps.pharmacy.urls")),
    path("api/v1/", include("apps.laboratory.urls")),
    path("api/v1/", include("apps.radiology.urls")),
    path("api/v1/", include("apps.ipd.urls")),
    path("api/v1/", include("apps.accounting.urls")),
    path("api/v1/", include("apps.reports.urls")),
    path("api/v1/", include("apps.insurance.urls")),
    path("api/v1/", include("apps.ot.urls")),
    path("api/v1/", include("apps.portal.urls")),
    path("api/v1/", include("apps.abdm.urls")),
    path("api/v1/", include("apps.ai_assist.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Same-origin SPA (Vite build) for Render / production demos.
urlpatterns += [
    re_path(
        r"^(?!api/|admin/|media/|static/|assets/).*$",
        SpaIndexView.as_view(),
        name="spa",
    ),
]
