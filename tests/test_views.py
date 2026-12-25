"""Tests for server-rendered HTML views, Atom feed, OpenAPI schema, and Docs."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from tracker.models import Incident, Service


@pytest.mark.django_db
def test_status_page_renders_services_and_incidents(
    client: Client,
    sample_service: Service,
    sample_incident: Incident,
) -> None:
    res = client.get("/")
    assert res.status_code == 200
    body = res.content.decode()
    assert "Statusboard" in body
    assert sample_service.name in body
    assert sample_incident.title in body
    assert "og:title" in body
    assert res.headers.get("X-Request-Id")


@pytest.mark.django_db
def test_incident_detail_and_404(client: Client, sample_incident: Incident) -> None:
    res = client.get(f"/incidents/{sample_incident.slug}/")
    assert res.status_code == 200
    assert sample_incident.title in res.content.decode()

    missing = client.get("/incidents/does-not-exist/")
    assert missing.status_code == 404


@pytest.mark.django_db
def test_atom_feed(client: Client, sample_incident: Incident) -> None:
    res = client.get("/feed.xml")
    assert res.status_code == 200
    assert "application/atom+xml" in res.headers["Content-Type"]
    body = res.content.decode()
    assert sample_incident.title in body


@pytest.mark.django_db
def test_openapi_schema_and_docs(client: Client) -> None:
    schema_res = client.get("/openapi.json")
    assert schema_res.status_code == 200
    schema: dict[str, Any] = schema_res.json()
    assert schema["openapi"] == "3.1.0"
    assert "/v1/services" in schema["paths"]
    assert "/v1/incidents" in schema["paths"]

    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "/openapi.json" in docs_res.content.decode()


@pytest.mark.django_db
def test_seeded_status_page(client: Client) -> None:
    call_command("seed")
    body = client.get("/").content.decode()
    assert "Degraded System Performance" in body
    assert body.count('class="card service-card"') == 6
    assert "Active incidents" in body
    assert "Resolved in 48" in body


@pytest.mark.django_db
def test_empty_status_page_has_no_operator_instructions(client: Client) -> None:
    body = client.get("/").content.decode()
    assert "No services are listed yet" in body
    assert "All Systems Operational" not in body
    assert "manage.py" not in body
    assert "Admin" not in body
