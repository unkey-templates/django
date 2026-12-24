"""URL configuration for Statusboard."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.renderers import OpenApiJsonRenderer
from drf_spectacular.views import SpectacularAPIView

from tracker import views
from tracker.feeds import IncidentAtomFeed

urlpatterns = [
    path("", views.status_page, name="status-page"),
    path("incidents/<slug:slug>/", views.incident_detail, name="incident-detail"),
    path("feed.xml", IncidentAtomFeed(), name="incident-feed"),
    path("healthz", views.healthz, name="healthz"),
    path(
        "openapi.json",
        SpectacularAPIView.as_view(renderer_classes=[OpenApiJsonRenderer]),
        name="openapi-schema",
    ),
    path("docs", views.api_docs, name="api-docs"),
    path("admin/", admin.site.urls),
    path("v1/", include("tracker.api_urls")),
]

handler404 = "tracker.views.custom_404"
handler500 = "tracker.views.custom_500"
