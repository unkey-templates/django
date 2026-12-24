"""Atom syndication feed for incident updates."""

from __future__ import annotations

from datetime import datetime

from django.contrib.syndication.views import Feed
from django.utils.feedgenerator import Atom1Feed

from tracker.models import Incident


class IncidentAtomFeed(Feed):  # type: ignore[type-arg]
    feed_type = Atom1Feed
    title = "Statusboard Incident Feed"
    link = "/"
    subtitle = "Latest service status incidents and resolution updates."

    def items(self) -> list[Incident]:
        return list(Incident.objects.prefetch_related("updates").order_by("-started_at")[:25])

    def item_title(self, item: Incident) -> str:
        return f"[{item.get_status_display()}] {item.title}"

    def item_description(self, item: Incident) -> str:
        latest = item.updates.first()
        if latest:
            return latest.message
        return f"Impact: {item.get_impact_display()}"

    def item_pubdate(self, item: Incident) -> datetime:
        return item.started_at

    def item_updateddate(self, item: Incident) -> datetime:
        return item.updated_at
