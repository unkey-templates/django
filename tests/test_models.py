"""Unit tests for models, overall status calculation, and seed command."""

from __future__ import annotations

import pytest
from django.core.management import call_command

from tracker.models import Incident, IncidentUpdate, Service, ServiceStatus, compute_overall_status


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
    assert svc_count == 4
    assert inc_count == 2
    assert upd_count == 5

    # Running seed a second time must not duplicate records
    call_command("seed")
    assert Service.objects.count() == svc_count
    assert Incident.objects.count() == inc_count
    assert IncidentUpdate.objects.count() == upd_count
