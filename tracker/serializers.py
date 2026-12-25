"""DRF serializers for Statusboard API v1."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.utils import timezone
from django.utils.text import slugify
from rest_framework import serializers

from tracker.models import Incident, IncidentImpact, IncidentStatus, IncidentUpdate, Service

if TYPE_CHECKING:
    _ServiceSerializerBase = serializers.ModelSerializer[Service]
    _UpdateSerializerBase = serializers.ModelSerializer[IncidentUpdate]
    _IncidentSerializerBase = serializers.ModelSerializer[Incident]
else:
    _ServiceSerializerBase = serializers.ModelSerializer
    _UpdateSerializerBase = serializers.ModelSerializer
    _IncidentSerializerBase = serializers.ModelSerializer


class ServiceSerializer(_ServiceSerializerBase):
    slug = serializers.SlugField(required=False, max_length=120)

    class Meta:
        model = Service
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "status",
            "display_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is None and not attrs.get("slug"):
            name = attrs.get("name", "")
            attrs["slug"] = slugify(name)
        slug = attrs.get("slug")
        if slug:
            qs = Service.objects.filter(slug=slug)
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"slug": "A service with this slug already exists."}
                )
        return attrs


class IncidentUpdateSerializer(_UpdateSerializerBase):
    class Meta:
        model = IncidentUpdate
        fields = ["id", "status", "message", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_message(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Message cannot be blank.")
        return cleaned


class IncidentSummarySerializer(_IncidentSerializerBase):
    services: Any = serializers.SlugRelatedField(
        many=True,
        read_only=True,
        slug_field="slug",
    )
    updates = IncidentUpdateSerializer(many=True, read_only=True)

    class Meta:
        model = Incident
        fields = [
            "id",
            "title",
            "slug",
            "status",
            "impact",
            "services",
            "started_at",
            "resolved_at",
            "created_at",
            "updated_at",
            "updates",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "updates"]


class IncidentWriteSerializer(_IncidentSerializerBase):
    slug = serializers.SlugField(required=False, max_length=200)
    status = serializers.ChoiceField(
        choices=IncidentStatus.choices,
        default=IncidentStatus.INVESTIGATING,
        required=False,
    )
    impact = serializers.ChoiceField(
        choices=IncidentImpact.choices,
        default=IncidentImpact.MINOR,
        required=False,
    )
    services = serializers.SlugRelatedField(
        many=True,
        slug_field="slug",
        queryset=Service.objects.all(),
        required=False,
    )
    message = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=False,
        help_text="Optional initial timeline update message when creating an incident.",
    )

    class Meta:
        model = Incident
        fields = [
            "id",
            "title",
            "slug",
            "status",
            "impact",
            "services",
            "started_at",
            "resolved_at",
            "message",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is None and not attrs.get("slug"):
            title = attrs.get("title", "")
            base_slug = slugify(title)[:190] or "incident"
            candidate = base_slug
            suffix = 2
            while Incident.objects.filter(slug=candidate).exists():
                candidate = f"{base_slug}-{suffix}"
                suffix += 1
            attrs["slug"] = candidate
        else:
            slug = attrs.get("slug")
            if slug:
                qs = Incident.objects.filter(slug=slug)
                if self.instance is not None:
                    qs = qs.exclude(pk=self.instance.pk)
                if qs.exists():
                    raise serializers.ValidationError(
                        {"slug": "An incident with this slug already exists."}
                    )

        new_status = attrs.get("status")
        if new_status == IncidentStatus.RESOLVED:
            if not attrs.get("resolved_at"):
                previous = self.instance.resolved_at if self.instance is not None else None
                attrs["resolved_at"] = previous or timezone.now()
        elif new_status is not None:
            attrs["resolved_at"] = None
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Incident:
        message = validated_data.pop("message", None)
        services = validated_data.pop("services", [])
        incident = Incident.objects.create(**validated_data)
        if services:
            incident.services.set(services)
        if message:
            IncidentUpdate.objects.create(
                incident=incident,
                status=incident.status,
                message=message.strip(),
            )
        return incident

    def update(self, instance: Incident, validated_data: dict[str, Any]) -> Incident:
        validated_data.pop("message", None)
        services = validated_data.pop("services", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if services is not None:
            instance.services.set(services)
        return instance
