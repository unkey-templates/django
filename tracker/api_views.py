"""Versioned JSON API views (/v1/)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.request import Request
from rest_framework.response import Response

from tracker.auth import RequireUnkeyWritePermission
from tracker.models import Incident, IncidentStatus, IncidentUpdate, Service
from tracker.serializers import (
    IncidentSummarySerializer,
    IncidentUpdateSerializer,
    IncidentWriteSerializer,
    ServiceSerializer,
)


class NoStoreMixin:
    """Attach Cache-Control: no-store to all /v1/ API responses."""

    def finalize_response(
        self,
        request: Request,
        response: Response,
        *args: Any,
        **kwargs: Any,
    ) -> Response:
        finalized: Response = super().finalize_response(request, response, *args, **kwargs)  # type: ignore[misc]
        finalized["Cache-Control"] = "no-store"
        return finalized


if TYPE_CHECKING:
    _ServiceListCreateBase = generics.ListCreateAPIView[Service]
    _ServiceDetailBase = generics.RetrieveUpdateDestroyAPIView[Service]
    _IncidentListCreateBase = generics.ListCreateAPIView[Incident]
    _IncidentDetailBase = generics.RetrieveUpdateDestroyAPIView[Incident]
    _IncidentUpdateCreateBase = generics.CreateAPIView[IncidentUpdate]
else:
    _ServiceListCreateBase = generics.ListCreateAPIView
    _ServiceDetailBase = generics.RetrieveUpdateDestroyAPIView
    _IncidentListCreateBase = generics.ListCreateAPIView
    _IncidentDetailBase = generics.RetrieveUpdateDestroyAPIView
    _IncidentUpdateCreateBase = generics.CreateAPIView


class ServiceListCreateView(NoStoreMixin, _ServiceListCreateBase):
    serializer_class = ServiceSerializer
    permission_classes = [RequireUnkeyWritePermission]

    def get_queryset(self) -> QuerySet[Service]:
        qs = Service.objects.all()
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    @extend_schema(
        summary="List monitored services",
        auth=[],
        parameters=[
            OpenApiParameter(
                name="status",
                description=(
                    "Filter services by status "
                    "(operational, degraded, partial_outage, major_outage)."
                ),
                required=False,
                type=str,
            )
        ],
    )
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(summary="Create a monitored service")
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().post(request, *args, **kwargs)


class ServiceDetailView(NoStoreMixin, _ServiceDetailBase):
    queryset = Service.objects.all()
    serializer_class = ServiceSerializer
    permission_classes = [RequireUnkeyWritePermission]
    lookup_field = "slug"
    http_method_names = ["get", "patch", "delete", "head", "options"]

    @extend_schema(summary="Get a monitored service by slug", auth=[])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(summary="Update a monitored service")
    def patch(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().patch(request, *args, **kwargs)

    @extend_schema(summary="Delete a monitored service")
    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().delete(request, *args, **kwargs)


class IncidentListCreateView(NoStoreMixin, _IncidentListCreateBase):
    permission_classes = [RequireUnkeyWritePermission]

    def get_queryset(self) -> QuerySet[Incident]:
        qs = Incident.objects.prefetch_related("services", "updates").all()
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        impact_filter = self.request.query_params.get("impact")
        if impact_filter:
            qs = qs.filter(impact=impact_filter)
        service_slug = self.request.query_params.get("service")
        if service_slug:
            qs = qs.filter(services__slug=service_slug)
        return qs

    def get_serializer_class(self) -> type[IncidentSummarySerializer | IncidentWriteSerializer]:
        if self.request.method == "POST":
            return IncidentWriteSerializer
        return IncidentSummarySerializer

    @extend_schema(
        summary="List incidents",
        auth=[],
        parameters=[
            OpenApiParameter(name="status", required=False, type=str),
            OpenApiParameter(name="impact", required=False, type=str),
            OpenApiParameter(name="service", required=False, type=str),
        ],
        responses={200: IncidentSummarySerializer(many=True)},
    )
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Create an incident",
        request=IncidentWriteSerializer,
        responses={201: IncidentSummarySerializer},
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = IncidentWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        incident = serializer.save()
        output = IncidentSummarySerializer(incident)
        return Response(output.data, status=status.HTTP_201_CREATED)


class IncidentDetailView(NoStoreMixin, _IncidentDetailBase):
    permission_classes = [RequireUnkeyWritePermission]
    lookup_field = "slug"
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self) -> QuerySet[Incident]:
        return Incident.objects.prefetch_related("services", "updates").all()

    def get_serializer_class(self) -> type[IncidentSummarySerializer | IncidentWriteSerializer]:
        if self.request.method == "PATCH":
            return IncidentWriteSerializer
        return IncidentSummarySerializer

    @extend_schema(summary="Get an incident by slug", auth=[])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Update an incident",
        request=IncidentWriteSerializer,
        responses={200: IncidentSummarySerializer},
    )
    def patch(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        serializer = IncidentWriteSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        return Response(IncidentSummarySerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Delete an incident")
    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().delete(request, *args, **kwargs)


class IncidentUpdateCreateView(NoStoreMixin, _IncidentUpdateCreateBase):
    serializer_class = IncidentUpdateSerializer
    permission_classes = [RequireUnkeyWritePermission]

    @extend_schema(
        summary="Post an update to an incident timeline",
        request=IncidentUpdateSerializer,
        responses={201: IncidentUpdateSerializer},
    )
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        incident = get_object_or_404(Incident, slug=kwargs["slug"])
        serializer = IncidentUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        update = serializer.save(incident=incident)

        # Synchronize the parent incident's status and resolved_at timestamp
        incident.status = update.status
        if update.status == IncidentStatus.RESOLVED and incident.resolved_at is None:
            incident.resolved_at = timezone.now()
        elif update.status != IncidentStatus.RESOLVED:
            incident.resolved_at = None
        incident.save(update_fields=["status", "resolved_at", "updated_at"])

        return Response(IncidentUpdateSerializer(update).data, status=status.HTTP_201_CREATED)
