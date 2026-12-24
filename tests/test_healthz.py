"""Tests for GET /healthz."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django.db import DatabaseError
from django.test import Client


@pytest.mark.django_db
def test_healthz_reports_up(client: Client) -> None:
    res = client.get("/healthz")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "up"
    assert isinstance(body["uptimeSeconds"], int)
    assert res.headers.get("Cache-Control") == "no-store"


@pytest.mark.django_db
def test_healthz_stays_200_when_database_is_down(client: Client) -> None:
    with patch("tracker.views.connection.cursor", side_effect=DatabaseError("connection refused")):
        res = client.get("/healthz")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "down"
