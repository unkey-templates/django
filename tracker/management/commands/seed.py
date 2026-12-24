"""Idempotent management command to seed realistic demo services and incidents."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from tracker.models import (
    Incident,
    IncidentImpact,
    IncidentStatus,
    IncidentUpdate,
    Service,
    ServiceStatus,
)


class Command(BaseCommand):
    help = "Seed Statusboard with sample services, incidents, and timeline updates (idempotent)."

    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()

        services_spec: list[dict[str, Any]] = [
            {
                "slug": "api-gateway",
                "name": "API Gateway",
                "description": "Edge routing, TLS termination, and request authentication.",
                "status": ServiceStatus.OPERATIONAL,
                "display_order": 1,
            },
            {
                "slug": "web-dashboard",
                "name": "Web Dashboard",
                "description": "Control plane UI for projects, environments, and deployments.",
                "status": ServiceStatus.OPERATIONAL,
                "display_order": 2,
            },
            {
                "slug": "build-pipeline",
                "name": "Build Pipeline",
                "description": "Automated Railpack builds and container image publishing.",
                "status": ServiceStatus.DEGRADED,
                "display_order": 3,
            },
            {
                "slug": "postgres-eu-west",
                "name": "Postgres (EU West)",
                "description": "Managed primary and read-replica database clusters.",
                "status": ServiceStatus.OPERATIONAL,
                "display_order": 4,
            },
        ]

        services: dict[str, Service] = {}
        for spec in services_spec:
            service, _ = Service.objects.update_or_create(
                slug=spec["slug"],
                defaults={
                    "name": spec["name"],
                    "description": spec["description"],
                    "status": spec["status"],
                    "display_order": spec["display_order"],
                },
            )
            services[spec["slug"]] = service

        # Active incident (degraded build queue)
        active_incident, created_active = Incident.objects.get_or_create(
            slug="elevated-build-queue-latency",
            defaults={
                "title": "Elevated build queue latency in EU builders",
                "status": IncidentStatus.MONITORING,
                "impact": IncidentImpact.MINOR,
                "started_at": now - timedelta(hours=2),
            },
        )
        active_incident.services.set([services["build-pipeline"]])
        if created_active or not active_incident.updates.exists():
            IncidentUpdate.objects.create(
                incident=active_incident,
                status=IncidentStatus.INVESTIGATING,
                message=(
                    "We are investigating elevated queue times for new builds "
                    "in our EU builder pool."
                ),
                created_at=now - timedelta(hours=2),
            )
            IncidentUpdate.objects.create(
                incident=active_incident,
                status=IncidentStatus.IDENTIFIED,
                message=(
                    "Identified an autoscaling lag on one builder node group. "
                    "Provisioning additional capacity now."
                ),
                created_at=now - timedelta(hours=1, minutes=20),
            )
            IncidentUpdate.objects.create(
                incident=active_incident,
                status=IncidentStatus.MONITORING,
                message=(
                    "Additional builder nodes are online and queue depth is back to normal. "
                    "Monitoring for stability."
                ),
                created_at=now - timedelta(minutes=25),
            )

        # Resolved incident
        resolved_incident, created_resolved = Incident.objects.get_or_create(
            slug="intermittent-tls-handshakes-us-east",
            defaults={
                "title": "Intermittent TLS handshake timeouts on US-East edge",
                "status": IncidentStatus.RESOLVED,
                "impact": IncidentImpact.MAJOR,
                "started_at": now - timedelta(days=3, hours=4),
                "resolved_at": now - timedelta(days=3, hours=3, minutes=12),
            },
        )
        resolved_incident.services.set([services["api-gateway"], services["web-dashboard"]])
        if created_resolved or not resolved_incident.updates.exists():
            IncidentUpdate.objects.create(
                incident=resolved_incident,
                status=IncidentStatus.INVESTIGATING,
                message=(
                    "Investigating reports of intermittent TLS timeouts for requests "
                    "routed through US-East."
                ),
                created_at=now - timedelta(days=3, hours=4),
            )
            IncidentUpdate.objects.create(
                incident=resolved_incident,
                status=IncidentStatus.RESOLVED,
                message=(
                    "Drained the affected edge POP and rotated the stale OCSP staple. "
                    "All traffic is healthy."
                ),
                created_at=now - timedelta(days=3, hours=3, minutes=12),
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Service.objects.count()} services and "
                f"{Incident.objects.count()} incidents."
            )
        )
