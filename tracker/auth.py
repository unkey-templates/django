"""Unkey gateway X-Unkey-Principal authentication and permission checks.

On Unkey, the gateway verifies API keys on protected routes, strips any
client-supplied X-Unkey-* headers, and forwards the verified caller in the
X-Unkey-Principal JSON header. This application never stores API keys.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from tracker.errors import ProblemError

STATUS_WRITE = "status.write"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class GatewayPrincipal:
    subject: str
    key_id: str
    key_space_id: str
    key_name: str | None
    roles: tuple[str, ...]
    permissions: tuple[str, ...]

    @property
    def is_authenticated(self) -> bool:
        return True


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def parse_principal(raw_header: str) -> GatewayPrincipal:
    """Parse and validate an X-Unkey-Principal v1 header."""
    try:
        parsed = json.loads(raw_header)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ProblemError(
            status_code=401,
            title="Unauthorized",
            detail="X-Unkey-Principal is malformed",
            error_type="https://statusboard.unkey.app/problems/unauthorized",
        ) from exc

    if not isinstance(parsed, dict):
        raise ProblemError(
            status_code=401,
            title="Unauthorized",
            detail="X-Unkey-Principal is malformed",
            error_type="https://statusboard.unkey.app/problems/unauthorized",
        )

    version = parsed.get("version")
    subject = parsed.get("subject")
    source = parsed.get("source")
    key = source.get("key") if isinstance(source, dict) else None

    if version != "v1" or not isinstance(subject, str) or len(subject) == 0:
        raise ProblemError(
            status_code=401,
            title="Unauthorized",
            detail="X-Unkey-Principal is malformed",
            error_type="https://statusboard.unkey.app/problems/unauthorized",
        )

    if not isinstance(key, dict):
        raise ProblemError(
            status_code=401,
            title="Unauthorized",
            detail="X-Unkey-Principal is malformed",
            error_type="https://statusboard.unkey.app/problems/unauthorized",
        )

    key_id = key.get("keyId")
    key_space_id = key.get("keySpaceId")
    name = key.get("name")
    roles = key.get("roles", [])
    permissions = key.get("permissions", [])

    if (
        not isinstance(key_id, str)
        or len(key_id) == 0
        or not isinstance(key_space_id, str)
        or len(key_space_id) == 0
        or not _is_str_list(roles)
        or not _is_str_list(permissions)
        or (name is not None and not isinstance(name, str))
    ):
        raise ProblemError(
            status_code=401,
            title="Unauthorized",
            detail="X-Unkey-Principal is malformed",
            error_type="https://statusboard.unkey.app/problems/unauthorized",
        )

    return GatewayPrincipal(
        subject=subject,
        key_id=key_id,
        key_space_id=key_space_id,
        key_name=name if isinstance(name, str) and len(name) > 0 else None,
        roles=tuple(roles),
        permissions=tuple(permissions),
    )


class RequireUnkeyWritePermission(BasePermission):
    """Allow public GET/HEAD/OPTIONS; require X-Unkey-Principal with status.write on writes."""

    required_permission = STATUS_WRITE

    def has_permission(self, request: Request, view: APIView) -> bool:
        if request.method in SAFE_METHODS:
            return True

        header = request.headers.get("X-Unkey-Principal")
        if header is None:
            raise ProblemError(
                status_code=401,
                title="Unauthorized",
                detail="X-Unkey-Principal is missing",
                error_type="https://statusboard.unkey.app/problems/unauthorized",
            )
        if len(header) == 0:
            raise ProblemError(
                status_code=401,
                title="Unauthorized",
                detail="X-Unkey-Principal is malformed",
                error_type="https://statusboard.unkey.app/problems/unauthorized",
            )

        principal = parse_principal(header)
        if self.required_permission not in principal.permissions:
            raise ProblemError(
                status_code=403,
                title="Forbidden",
                detail=f"Missing permission {self.required_permission}",
                error_type="https://statusboard.unkey.app/problems/forbidden",
            )

        request.META["UNKEY_PRINCIPAL"] = principal
        return True
