"""Server-rendered public UI views, health check, docs, and error pages."""

from __future__ import annotations

import time

from django.conf import settings
from django.db import DatabaseError, connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from tracker.history import HISTORY_DAYS, build_service_history
from tracker.models import Incident, IncidentStatus, Service, compute_overall_status


def status_page(request: HttpRequest) -> HttpResponse:
    """Public status page showing overall health, services, active and resolved incidents."""
    now = timezone.now()
    services = list(Service.objects.all())
    overall_code, overall_label = compute_overall_status(services)

    if not services:
        # Without services there is nothing to report as operational.
        overall_code, overall_label = "unknown", "Service Status"

    active_incidents = list(
        Incident.objects.exclude(status=IncidentStatus.RESOLVED)
        .prefetch_related("services", "updates")
        .order_by("-started_at")
    )
    resolved_incidents = list(
        Incident.objects.filter(status=IncidentStatus.RESOLVED)
        .prefetch_related("services", "updates")
        .order_by("-started_at")[:10]
    )

    return render(
        request,
        "tracker/status.html",
        {
            "overall_code": overall_code,
            "overall_label": overall_label,
            "service_history": build_service_history(services, now),
            "history_days": HISTORY_DAYS,
            "checked_at": now,
            "active_incidents": active_incidents,
            "resolved_incidents": resolved_incidents,
        },
    )


def incident_detail(request: HttpRequest, slug: str) -> HttpResponse:
    """Detailed timeline page for a single incident."""
    incident = get_object_or_404(
        Incident.objects.prefetch_related("services", "updates"),
        slug=slug,
    )
    return render(
        request,
        "tracker/incident_detail.html",
        {"incident": incident},
    )


def api_docs(request: HttpRequest) -> HttpResponse:
    """Interactive Scalar API reference backed by /openapi.json."""
    return render(request, "tracker/docs.html")


def healthz(request: HttpRequest) -> JsonResponse:
    """Process health endpoint. Always returns 200 while the process can serve traffic."""
    db_status = "up"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except (DatabaseError, Exception):
        db_status = "down"

    uptime_seconds = int(max(0.0, time.monotonic() - settings.STARTED_AT))
    response = JsonResponse(
        {
            "status": "ok",
            "database": db_status,
            "uptimeSeconds": uptime_seconds,
        },
        status=200,
    )
    response["Cache-Control"] = "no-store"
    return response


def custom_404(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    return render(request, "404.html", status=404)


def custom_500(request: HttpRequest) -> HttpResponse:
    return render(request, "500.html", status=500)
