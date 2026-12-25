"""Per-service daily incident history for the public status page."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from django.db.models import Q

from tracker.models import Incident, IncidentImpact, IncidentStatus, Service

HISTORY_DAYS = 90

IMPACT_SEVERITY: dict[str, int] = {
    IncidentImpact.NONE: 0,
    IncidentImpact.MINOR: 1,
    IncidentImpact.MAJOR: 2,
    IncidentImpact.CRITICAL: 3,
}


@dataclass
class HistoryDay:
    date: date
    impact: str = IncidentImpact.NONE.value

    @property
    def label(self) -> str:
        if self.impact == IncidentImpact.NONE:
            return "No incidents"
        return f"{IncidentImpact(self.impact).label} impact"


@dataclass
class ServiceHistory:
    service: Service
    days: list[HistoryDay]
    incident_ids: set[int] = field(default_factory=set)

    @property
    def incident_count(self) -> int:
        return len(self.incident_ids)


def build_service_history(services: Iterable[Service], now: datetime) -> list[ServiceHistory]:
    """Return the worst recorded incident impact per UTC day, oldest day first."""
    today = now.astimezone(UTC).date()
    first_day = today - timedelta(days=HISTORY_DAYS - 1)
    window_start = datetime.combine(first_day, datetime.min.time(), tzinfo=UTC)

    histories = {
        service.pk: ServiceHistory(
            service=service,
            days=[HistoryDay(first_day + timedelta(days=i)) for i in range(HISTORY_DAYS)],
        )
        for service in services
    }

    incidents = (
        Incident.objects.filter(started_at__lte=now)
        .filter(
            ~Q(status=IncidentStatus.RESOLVED)
            | Q(resolved_at__gte=window_start)
            | Q(started_at__gte=window_start)
        )
        .exclude(impact=IncidentImpact.NONE)
        .prefetch_related("services")
    )
    for incident in incidents:
        started = incident.started_at.astimezone(UTC).date()
        if incident.is_resolved:
            ended = (incident.resolved_at or incident.started_at).astimezone(UTC).date()
        else:
            ended = today
        start_index = max(0, (started - first_day).days)
        end_index = min(HISTORY_DAYS - 1, (ended - first_day).days)

        for service in incident.services.all():
            history = histories.get(service.pk)
            if history is None:
                continue
            history.incident_ids.add(incident.pk)
            for day in history.days[start_index : end_index + 1]:
                if IMPACT_SEVERITY[incident.impact] > IMPACT_SEVERITY[day.impact]:
                    day.impact = incident.impact

    return list(histories.values())
