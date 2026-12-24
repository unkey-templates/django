"""Relational models for services, incidents, and incident updates."""

from __future__ import annotations

from collections.abc import Iterable

from django.db import models
from django.urls import reverse
from django.utils import timezone


class ServiceStatus(models.TextChoices):
    OPERATIONAL = "operational", "Operational"
    DEGRADED = "degraded", "Degraded Performance"
    PARTIAL_OUTAGE = "partial_outage", "Partial Outage"
    MAJOR_OUTAGE = "major_outage", "Major Outage"


class IncidentStatus(models.TextChoices):
    INVESTIGATING = "investigating", "Investigating"
    IDENTIFIED = "identified", "Identified"
    MONITORING = "monitoring", "Monitoring"
    RESOLVED = "resolved", "Resolved"


class IncidentImpact(models.TextChoices):
    NONE = "none", "None"
    MINOR = "minor", "Minor"
    MAJOR = "major", "Major"
    CRITICAL = "critical", "Critical"


SERVICE_STATUS_SEVERITY: dict[str, int] = {
    ServiceStatus.OPERATIONAL: 0,
    ServiceStatus.DEGRADED: 1,
    ServiceStatus.PARTIAL_OUTAGE: 2,
    ServiceStatus.MAJOR_OUTAGE: 3,
}


class Service(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=ServiceStatus.choices,
        default=ServiceStatus.OPERATIONAL,
    )
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name


class Incident(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    status = models.CharField(
        max_length=20,
        choices=IncidentStatus.choices,
        default=IncidentStatus.INVESTIGATING,
    )
    impact = models.CharField(
        max_length=20,
        choices=IncidentImpact.choices,
        default=IncidentImpact.MINOR,
    )
    services = models.ManyToManyField(
        Service,
        related_name="incidents",
        blank=True,
    )
    started_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-started_at", "-created_at"]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("incident-detail", kwargs={"slug": self.slug})

    @property
    def is_resolved(self) -> bool:
        return self.status == IncidentStatus.RESOLVED


class IncidentUpdate(models.Model):
    incident = models.ForeignKey(
        Incident,
        on_delete=models.CASCADE,
        related_name="updates",
    )
    status = models.CharField(
        max_length=20,
        choices=IncidentStatus.choices,
    )
    message = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.incident.slug} [{self.status}]"


def compute_overall_status(services: Iterable[Service]) -> tuple[str, str]:
    """Return (status_code, human_label) summarizing all monitored services."""
    worst = ServiceStatus.OPERATIONAL
    worst_rank = 0
    for svc in services:
        rank = SERVICE_STATUS_SEVERITY.get(svc.status, 0)
        if rank > worst_rank:
            worst = ServiceStatus(svc.status)
            worst_rank = rank

    labels = {
        ServiceStatus.OPERATIONAL: "All Systems Operational",
        ServiceStatus.DEGRADED: "Degraded System Performance",
        ServiceStatus.PARTIAL_OUTAGE: "Partial System Outage",
        ServiceStatus.MAJOR_OUTAGE: "Major System Outage",
    }
    return worst.value, labels[worst]
