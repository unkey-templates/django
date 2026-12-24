"""Shared pytest fixtures for Statusboard."""

from __future__ import annotations

import json
from typing import Any

import pytest

from tracker.models import (
    Incident,
    IncidentImpact,
    IncidentStatus,
    IncidentUpdate,
    Service,
    ServiceStatus,
)


def make_principal_header(
    *,
    subject: str = "user_test",
    key_id: str = "key_test",
    key_space_id: str = "ks_test",
    name: str = "Test Key",
    roles: list[str] | None = None,
    permissions: list[str] | None = None,
) -> str:
    payload: dict[str, Any] = {
        "version": "v1",
        "subject": subject,
        "source": {
            "key": {
                "keyId": key_id,
                "keySpaceId": key_space_id,
                "name": name,
                "roles": roles if roles is not None else [],
                "permissions": permissions if permissions is not None else ["status.write"],
            }
        },
    }
    return json.dumps(payload)


@pytest.fixture
def write_auth_headers() -> dict[str, str]:
    return {"X-Unkey-Principal": make_principal_header(permissions=["status.write"])}


@pytest.fixture
def readonly_auth_headers() -> dict[str, str]:
    return {"X-Unkey-Principal": make_principal_header(permissions=["status.read"])}


@pytest.fixture
def sample_service(db: Any) -> Service:
    return Service.objects.create(
        name="API Gateway",
        slug="api-gateway",
        description="Edge routing and authentication.",
        status=ServiceStatus.OPERATIONAL,
        display_order=1,
    )


@pytest.fixture
def sample_incident(db: Any, sample_service: Service) -> Incident:
    incident = Incident.objects.create(
        title="Elevated API latency",
        slug="elevated-api-latency",
        status=IncidentStatus.INVESTIGATING,
        impact=IncidentImpact.MINOR,
    )
    incident.services.add(sample_service)
    IncidentUpdate.objects.create(
        incident=incident,
        status=IncidentStatus.INVESTIGATING,
        message="Investigating elevated latency in EU.",
    )
    return incident
