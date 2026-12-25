"""Tests for the daily incident history shown on the status page."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tracker.history import HISTORY_DAYS, build_service_history
from tracker.models import Incident, IncidentImpact, IncidentStatus, Service

NOW = datetime(2026, 3, 31, 12, 0, tzinfo=UTC)


def add_incident(
    service: Service,
    slug: str,
    impact: IncidentImpact,
    started_days_ago: int,
    resolved_days_ago: int | None,
) -> None:
    resolved = resolved_days_ago is not None
    incident = Incident.objects.create(
        title=slug,
        slug=slug,
        impact=impact,
        status=IncidentStatus.RESOLVED if resolved else IncidentStatus.INVESTIGATING,
        started_at=NOW - timedelta(days=started_days_ago),
        resolved_at=(
            NOW - timedelta(days=resolved_days_ago) if resolved_days_ago is not None else None
        ),
    )
    incident.services.add(service)


@pytest.mark.django_db
def test_history_marks_worst_impact_per_day(sample_service: Service) -> None:
    add_incident(sample_service, "minor", IncidentImpact.MINOR, 5, 3)
    add_incident(sample_service, "major", IncidentImpact.MAJOR, 4, 4)
    add_incident(sample_service, "ongoing", IncidentImpact.MINOR, 1, None)
    add_incident(sample_service, "notice", IncidentImpact.NONE, 10, 9)
    add_incident(sample_service, "expired", IncidentImpact.CRITICAL, 200, 190)
    add_incident(sample_service, "overlap", IncidentImpact.CRITICAL, 120, HISTORY_DAYS - 1)

    [history] = build_service_history([sample_service], NOW)

    impacts = [day.impact for day in history.days]
    assert len(impacts) == HISTORY_DAYS
    assert history.days[-1].date == NOW.date()
    assert impacts[-6:] == ["minor", "major", "minor", "none", "minor", "minor"]
    assert impacts[0] == "critical"
    assert set(impacts[1:-6]) == {"none"}
    assert history.incident_count == 4
