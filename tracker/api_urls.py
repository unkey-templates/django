"""URL routes for /v1/ JSON API."""

from django.urls import path

from tracker.api_views import (
    IncidentDetailView,
    IncidentListCreateView,
    IncidentUpdateCreateView,
    ServiceDetailView,
    ServiceListCreateView,
)

urlpatterns = [
    path("services", ServiceListCreateView.as_view(), name="api-service-list"),
    path("services/<slug:slug>", ServiceDetailView.as_view(), name="api-service-detail"),
    path("incidents", IncidentListCreateView.as_view(), name="api-incident-list"),
    path("incidents/<slug:slug>", IncidentDetailView.as_view(), name="api-incident-detail"),
    path(
        "incidents/<slug:slug>/updates",
        IncidentUpdateCreateView.as_view(),
        name="api-incident-update-create",
    ),
]
