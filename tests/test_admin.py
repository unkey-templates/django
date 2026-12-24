"""Tests for Django Admin registrations and views."""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User
from django.test import Client

from tracker.models import Incident, Service


@pytest.mark.django_db
def test_admin_changelists_render_for_superuser(
    client: Client,
    sample_service: Service,
    sample_incident: Incident,
) -> None:
    admin_user = User.objects.create_superuser(
        username="admin",
        email="admin@example.com",
        password="admin-test-password-123",
    )
    client.force_login(admin_user)

    for path in (
        "/admin/tracker/service/",
        "/admin/tracker/incident/",
        f"/admin/tracker/incident/{sample_incident.pk}/change/",
        "/admin/tracker/incidentupdate/",
    ):
        res = client.get(path)
        assert res.status_code == 200
