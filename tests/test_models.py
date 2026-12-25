"""Unit tests for models, overall status calculation, and seed command."""

from __future__ import annotations

import pytest
from django.core.management import call_command

from tracker.models import (
    Incident,
    IncidentStatus,
    IncidentUpdate,
    Service,
    ServiceStatus,
    compute_overall_status,
)


@pytest.mark.django_db
def test_compute_overall_status_picks_highest_severity() -> None:
    s1 = Service.objects.create(name="Web", slug="web", status=ServiceStatus.OPERATIONAL)
    s2 = Service.objects.create(name="API", slug="api", status=ServiceStatus.DEGRADED)
    code, label = compute_overall_status([s1, s2])
    assert code == "degraded"
    assert label == "Degraded System Performance"

    s3 = Service.objects.create(name="DB", slug="db", status=ServiceStatus.MAJOR_OUTAGE)
    code, label = compute_overall_status([s1, s2, s3])
    assert code == "major_outage"
    assert label == "Major System Outage"


@pytest.mark.django_db
def test_seed_command_is_idempotent() -> None:
    call_command("seed")
    svc_count = Service.objects.count()
    inc_count = Incident.objects.count()
    upd_count = IncidentUpdate.objects.count()
    assert svc_count == 6
    assert inc_count == 4
    assert upd_count == 11

    # Running seed a second time must not duplicate records
    call_command("seed")
    assert Service.objects.count() == svc_count
    assert Incident.objects.count() == inc_count
    assert IncidentUpdate.objects.count() == upd_count


@pytest.mark.django_db
def test_seed_resets_sample_records_and_keeps_others(sample_incident: Incident) -> None:
    call_command("seed")
    seeded = Incident.objects.get(slug="delayed-webhook-deliveries")
    first_started_at = seeded.started_at
    seeded.status = IncidentStatus.RESOLVED
    seeded.save()

    call_command("seed")
    seeded.refresh_from_db()
    assert seeded.status == IncidentStatus.MONITORING
    assert seeded.started_at > first_started_at

    sample_incident.refresh_from_db()
    assert sample_incident.title == "Elevated API latency"
    assert sample_incident.updates.count() == 1
