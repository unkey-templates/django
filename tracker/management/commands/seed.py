"""Idempotent management command that loads sample services and incidents."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tracker.models import (
    Incident,
    IncidentImpact,
    IncidentStatus,
    IncidentUpdate,
    Service,
    ServiceStatus,
)

SERVICES: list[dict[str, Any]] = [
    {
        "slug": "api-gateway",
        "name": "API Gateway",
        "description": "Public REST API and request routing.",
        "status": ServiceStatus.OPERATIONAL,
    },
    {
        "slug": "web-dashboard",
        "name": "Web Dashboard",
        "description": "Account management, reporting, and settings.",
        "status": ServiceStatus.OPERATIONAL,
    },
    {
        "slug": "authentication",
        "name": "Authentication",
        "description": "Sign-in, single sign-on, and sessions.",
        "status": ServiceStatus.OPERATIONAL,
    },
    {
        "slug": "webhooks",
        "name": "Webhooks",
        "description": "Event delivery to customer endpoints.",
        "status": ServiceStatus.DEGRADED,
    },
    {
        "slug": "postgres-eu-west",
        "name": "Postgres (EU West)",
        "description": "Primary database and read replicas.",
        "status": ServiceStatus.OPERATIONAL,
    },
    {
        "slug": "file-storage",
        "name": "File Storage",
        "description": "Uploads, exports, and media delivery.",
        "status": ServiceStatus.OPERATIONAL,
    },
]

# "started" is how long before now the incident began. Each update is
# (time after the start, status, message), oldest first. An incident takes its
# status from the last update, and its resolution time when that is "resolved".
INCIDENTS: list[dict[str, Any]] = [
    {
        "slug": "delayed-webhook-deliveries",
        "title": "Delayed webhook deliveries",
        "impact": IncidentImpact.MINOR,
        "services": ["webhooks"],
        "started": timedelta(hours=2),
        "updates": [
            (
                timedelta(0),
                IncidentStatus.INVESTIGATING,
                "Some webhook events are arriving later than usual. We are investigating.",
            ),
            (
                timedelta(minutes=40),
                IncidentStatus.IDENTIFIED,
                "A burst of retries filled the delivery queue. We are adding workers to clear it.",
            ),
            (
                timedelta(minutes=95),
                IncidentStatus.MONITORING,
                "The backlog is clearing and new events are delivered within a minute. "
                "No events were lost.",
            ),
        ],
    },
    {
        "slug": "api-connection-timeouts-us-east",
        "title": "API connection timeouts in US East",
        "impact": IncidentImpact.MAJOR,
        "services": ["api-gateway", "web-dashboard"],
        "started": timedelta(days=6, hours=4),
        "updates": [
            (
                timedelta(0),
                IncidentStatus.INVESTIGATING,
                "We are investigating connection timeouts for requests routed through US East.",
            ),
            (
                timedelta(minutes=14),
                IncidentStatus.IDENTIFIED,
                "One load balancer is dropping new connections. We are moving traffic off it.",
            ),
            (
                timedelta(minutes=48),
                IncidentStatus.RESOLVED,
                "Traffic was moved to healthy load balancers and error rates are back to normal.",
            ),
        ],
    },
    {
        "slug": "slow-file-uploads",
        "title": "Slow file uploads",
        "impact": IncidentImpact.MINOR,
        "services": ["file-storage"],
        "started": timedelta(days=23, hours=7),
        "updates": [
            (
                timedelta(0),
                IncidentStatus.INVESTIGATING,
                "Uploads larger than 50 MB are taking longer than expected.",
            ),
            (
                timedelta(hours=1, minutes=25),
                IncidentStatus.RESOLVED,
                "A configuration change that limited upload throughput was rolled back.",
            ),
        ],
    },
    {
        "slug": "database-failover-eu-west",
        "title": "Database failover in EU West",
        "impact": IncidentImpact.CRITICAL,
        "services": ["postgres-eu-west", "api-gateway", "authentication"],
        "started": timedelta(days=52, hours=11),
        "updates": [
            (
                timedelta(0),
                IncidentStatus.INVESTIGATING,
                "Requests in EU West are failing. We are investigating.",
            ),
            (
                timedelta(minutes=6),
                IncidentStatus.IDENTIFIED,
                "The primary database is unreachable. We are promoting a replica.",
            ),
            (
                timedelta(minutes=19),
                IncidentStatus.RESOLVED,
                "A replica was promoted to primary and all services recovered. No data was lost.",
            ),
        ],
    },
]


class Command(BaseCommand):
    help = (
        "Load sample services and incidents. Safe to run again: sample records are reset "
        "with current timestamps and all other records are left alone."
    )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()

        services: dict[str, Service] = {}
        for order, spec in enumerate(SERVICES, start=1):
            services[spec["slug"]], _ = Service.objects.update_or_create(
                slug=spec["slug"],
                defaults={
                    "name": spec["name"],
                    "description": spec["description"],
                    "status": spec["status"],
                    "display_order": order,
                },
            )

        for spec in INCIDENTS:
            started_at = now - spec["started"]
            last_offset, last_status, _message = spec["updates"][-1]
            resolved = last_status == IncidentStatus.RESOLVED
            incident, _ = Incident.objects.update_or_create(
                slug=spec["slug"],
                defaults={
                    "title": spec["title"],
                    "impact": spec["impact"],
                    "status": last_status,
                    "started_at": started_at,
                    "resolved_at": started_at + last_offset if resolved else None,
                },
            )
            incident.services.set([services[slug] for slug in spec["services"]])
            incident.updates.all().delete()
            IncidentUpdate.objects.bulk_create(
                IncidentUpdate(
                    incident=incident,
                    status=status,
                    message=message,
                    created_at=started_at + offset,
                )
                for offset, status, message in spec["updates"]
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(SERVICES)} sample services and {len(INCIDENTS)} sample incidents."
            )
        )
