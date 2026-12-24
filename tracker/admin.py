"""Django Admin registrations for Statusboard."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib import admin

from tracker.models import Incident, IncidentUpdate, Service

if TYPE_CHECKING:
    _TabularInlineBase = admin.TabularInline[IncidentUpdate, Incident]
    _ServiceAdminBase = admin.ModelAdmin[Service]
    _IncidentAdminBase = admin.ModelAdmin[Incident]
    _UpdateAdminBase = admin.ModelAdmin[IncidentUpdate]
else:
    _TabularInlineBase = admin.TabularInline
    _ServiceAdminBase = admin.ModelAdmin
    _IncidentAdminBase = admin.ModelAdmin
    _UpdateAdminBase = admin.ModelAdmin


class IncidentUpdateInline(_TabularInlineBase):
    model = IncidentUpdate
    extra = 1
    fields = ("status", "message", "created_at")
    ordering = ("-created_at",)


@admin.register(Service)
class ServiceAdmin(_ServiceAdminBase):
    list_display = ("name", "slug", "status", "display_order", "updated_at")
    list_filter = ("status",)
    search_fields = ("name", "slug", "description")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("display_order", "name")


@admin.register(Incident)
class IncidentAdmin(_IncidentAdminBase):
    list_display = ("title", "slug", "status", "impact", "started_at", "resolved_at")
    list_filter = ("status", "impact")
    search_fields = ("title", "slug")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("services",)
    inlines = [IncidentUpdateInline]
    date_hierarchy = "started_at"


@admin.register(IncidentUpdate)
class IncidentUpdateAdmin(_UpdateAdminBase):
    list_display = ("incident", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("incident__title", "message")
