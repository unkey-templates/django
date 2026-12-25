"""Tests for /v1/ JSON API: public reads, Unkey gateway auth, pagination, and RFC 9457 errors."""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client

from tracker.models import Incident, Service, ServiceStatus


@pytest.mark.django_db
def test_public_read_endpoints_and_pagination(
    client: Client,
    sample_service: Service,
    sample_incident: Incident,
) -> None:
    Service.objects.create(
        name="Billing", slug="billing", status=ServiceStatus.DEGRADED, display_order=2
    )

    res = client.get("/v1/services?limit=1&page=1")
    assert res.status_code == 200
    assert res.headers.get("Cache-Control") == "no-store"
    body = res.json()
    assert len(body["data"]) == 1
    assert body["pagination"]["total"] == 2
    assert body["pagination"]["hasNext"] is True

    detail = client.get(f"/v1/services/{sample_service.slug}")
    assert detail.status_code == 200
    assert detail.json()["slug"] == sample_service.slug

    inc_list = client.get("/v1/incidents")
    assert inc_list.status_code == 200
    assert len(inc_list.json()["data"]) == 1

    inc_detail = client.get(f"/v1/incidents/{sample_incident.slug}")
    assert inc_detail.status_code == 200
    assert len(inc_detail.json()["updates"]) == 1


@pytest.mark.django_db
def test_write_endpoints_require_unkey_principal_and_permission(
    client: Client,
    readonly_auth_headers: dict[str, str],
) -> None:
    payload = json.dumps({"title": "Unauthorized incident"})

    # Missing header -> 401 RFC 9457
    res_missing = client.post("/v1/incidents", data=payload, content_type="application/json")
    assert res_missing.status_code == 401
    assert res_missing.headers["Content-Type"].startswith("application/problem+json")
    body = res_missing.json()
    assert body["status"] == 401
    assert body["detail"] == "X-Unkey-Principal is missing"
    assert body["instance"] == "/v1/incidents"

    # Malformed header -> 401 RFC 9457
    res_bad = client.post(
        "/v1/incidents",
        data=payload,
        content_type="application/json",
        headers={"X-Unkey-Principal": "{not-json"},
    )
    assert res_bad.status_code == 401
    assert res_bad.headers["Content-Type"].startswith("application/problem+json")

    # Valid principal without status.write -> 403 RFC 9457
    res_forbidden = client.post(
        "/v1/incidents",
        data=payload,
        content_type="application/json",
        headers=readonly_auth_headers,
    )
    assert res_forbidden.status_code == 403
    assert res_forbidden.headers["Content-Type"].startswith("application/problem+json")
    assert "status.write" in res_forbidden.json()["detail"]


@pytest.mark.django_db
def test_authenticated_service_crud_and_validation_errors(
    client: Client,
    write_auth_headers: dict[str, str],
) -> None:
    # Create service
    res = client.post(
        "/v1/services",
        data=json.dumps({"name": "Edge DNS", "description": "Authoritative DNS"}),
        content_type="application/json",
        headers=write_auth_headers,
    )
    assert res.status_code == 201
    created = res.json()
    assert created["slug"] == "edge-dns"

    # Validation error -> 422 RFC 9457
    bad = client.post(
        "/v1/services",
        data=json.dumps({"name": "Edge DNS", "slug": "edge-dns", "status": "bogus"}),
        content_type="application/json",
        headers=write_auth_headers,
    )
    assert bad.status_code == 422
    assert bad.headers["Content-Type"].startswith("application/problem+json")
    problem: dict[str, Any] = bad.json()
    assert problem["status"] == 422
    assert len(problem["errors"]) >= 1

    # Patch service
    patched = client.patch(
        "/v1/services/edge-dns",
        data=json.dumps({"status": "degraded"}),
        content_type="application/json",
        headers=write_auth_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "degraded"

    # Delete service
    deleted = client.delete("/v1/services/edge-dns", headers=write_auth_headers)
    assert deleted.status_code == 204

    # 404 RFC 9457 on missing slug
    not_found = client.get("/v1/services/edge-dns")
    assert not_found.status_code == 404
    assert not_found.headers["Content-Type"].startswith("application/problem+json")


@pytest.mark.django_db
def test_authenticated_incident_and_timeline_update_flow(
    client: Client,
    sample_service: Service,
    write_auth_headers: dict[str, str],
) -> None:
    res = client.post(
        "/v1/incidents",
        data=json.dumps(
            {
                "title": "Database failover in EU West",
                "impact": "major",
                "services": [sample_service.slug],
                "message": "Failover triggered; investigating brief connection errors.",
            }
        ),
        content_type="application/json",
        headers=write_auth_headers,
    )
    assert res.status_code == 201
    created = res.json()
    slug = created["slug"]
    assert created["status"] == "investigating"
    assert len(created["updates"]) == 1

    # Post resolution update
    upd = client.post(
        f"/v1/incidents/{slug}/updates",
        data=json.dumps(
            {
                "status": "resolved",
                "message": "Primary replica promoted and all connections recovered.",
            }
        ),
        content_type="application/json",
        headers=write_auth_headers,
    )
    assert upd.status_code == 201

    refreshed = client.get(f"/v1/incidents/{slug}").json()
    assert refreshed["status"] == "resolved"
    assert refreshed["resolved_at"] is not None
    assert len(refreshed["updates"]) == 2


@pytest.mark.django_db
def test_patching_incident_status_keeps_resolved_at_consistent(
    client: Client,
    sample_incident: Incident,
    write_auth_headers: dict[str, str],
) -> None:
    def patch_status(value: str) -> dict[str, Any]:
        res = client.patch(
            f"/v1/incidents/{sample_incident.slug}",
            data=json.dumps({"status": value}),
            content_type="application/json",
            headers=write_auth_headers,
        )
        assert res.status_code == 200
        body: dict[str, Any] = res.json()
        return body

    resolved_at = patch_status("resolved")["resolved_at"]
    assert resolved_at is not None
    assert patch_status("resolved")["resolved_at"] == resolved_at
    assert patch_status("investigating")["resolved_at"] is None
