"""Consistent page-number pagination for /v1/ list endpoints."""

from __future__ import annotations

from typing import Any

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StatusboardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "limit"
    max_page_size = 100

    def get_paginated_response(self, data: Any) -> Response:
        if self.page is None or self.request is None:
            raise RuntimeError("Pagination called before paginate_queryset")
        return Response(
            {
                "data": data,
                "pagination": {
                    "page": self.page.number,
                    "limit": self.get_page_size(self.request),
                    "total": self.page.paginator.count,
                    "hasNext": self.page.has_next(),
                    "hasPrevious": self.page.has_previous(),
                },
            }
        )

    def get_paginated_response_schema(self, schema: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["data", "pagination"],
            "properties": {
                "data": schema,
                "pagination": {
                    "type": "object",
                    "required": ["page", "limit", "total", "hasNext", "hasPrevious"],
                    "properties": {
                        "page": {"type": "integer", "example": 1},
                        "limit": {"type": "integer", "example": 20},
                        "total": {"type": "integer", "example": 4},
                        "hasNext": {"type": "boolean", "example": False},
                        "hasPrevious": {"type": "boolean", "example": False},
                    },
                },
            },
        }
