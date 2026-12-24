"""RFC 9457 application/problem+json error formatting for DRF."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("tracker")

PROBLEM_MEDIA_TYPE = "application/problem+json"


class ProblemError(Exception):
    """Structured API error rendered as RFC 9457 application/problem+json."""

    def __init__(
        self,
        *,
        status_code: int,
        title: str,
        detail: str,
        error_type: str = "about:blank",
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.title = title
        self.detail = detail
        self.error_type = error_type
        self.errors = errors or []


def _flatten_validation_errors(data: Any, prefix: str = "") -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    if isinstance(data, dict):
        for field, value in data.items():
            path = f"{prefix}.{field}" if prefix else str(field)
            items.extend(_flatten_validation_errors(value, path))
    elif isinstance(data, list):
        for entry in data:
            if isinstance(entry, (dict, list)):
                items.extend(_flatten_validation_errors(entry, prefix))
            else:
                items.append({"field": prefix or "non_field_errors", "message": str(entry)})
    else:
        items.append({"field": prefix or "non_field_errors", "message": str(data)})
    return items


def _request_meta(context: dict[str, Any]) -> tuple[str, str]:
    request = context.get("request")
    if isinstance(request, Request):
        instance = request.path
        request_id = str(request.META.get("STATUSBOARD_REQUEST_ID", ""))
        return instance, request_id
    return "", ""


def problem_response(
    *,
    status_code: int,
    title: str,
    detail: str,
    instance: str,
    request_id: str,
    error_type: str = "about:blank",
    errors: list[dict[str, Any]] | None = None,
) -> Response:
    payload: dict[str, Any] = {
        "type": error_type,
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
        "requestId": request_id,
    }
    if errors:
        payload["errors"] = errors
    response = Response(payload, status=status_code, content_type=PROBLEM_MEDIA_TYPE)
    response["Cache-Control"] = "no-store"
    return response


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Convert all DRF and domain exceptions into RFC 9457 problem+json responses."""
    instance, request_id = _request_meta(context)

    if isinstance(exc, ProblemError):
        return problem_response(
            status_code=exc.status_code,
            title=exc.title,
            detail=exc.detail,
            instance=instance,
            request_id=request_id,
            error_type=exc.error_type,
            errors=exc.errors,
        )

    if isinstance(exc, drf_exceptions.ValidationError):
        flat = _flatten_validation_errors(exc.detail)
        return problem_response(
            status_code=422,
            title="Unprocessable Entity",
            detail="Request validation failed",
            instance=instance,
            request_id=request_id,
            error_type="https://statusboard.unkey.app/problems/validation-error",
            errors=flat,
        )

    if isinstance(exc, (Http404, ObjectDoesNotExist)):
        return problem_response(
            status_code=404,
            title="Not Found",
            detail="The requested resource was not found",
            instance=instance,
            request_id=request_id,
            error_type="https://statusboard.unkey.app/problems/not-found",
        )

    response = drf_exception_handler(exc, context)
    if response is not None:
        status_code = response.status_code
        try:
            title = HTTPStatus(status_code).phrase
        except ValueError:
            title = "Error"
        detail = ""
        if isinstance(response.data, dict) and "detail" in response.data:
            detail = str(response.data["detail"])
        else:
            detail = str(exc)
        return problem_response(
            status_code=status_code,
            title=title,
            detail=detail,
            instance=instance,
            request_id=request_id,
            error_type=f"https://statusboard.unkey.app/problems/http-{status_code}",
        )

    logger.exception("Unhandled API exception", extra={"request_id": request_id})
    return problem_response(
        status_code=500,
        title="Internal Server Error",
        detail="An unexpected error occurred",
        instance=instance,
        request_id=request_id,
        error_type="https://statusboard.unkey.app/problems/internal-error",
    )
