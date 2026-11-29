from django.contrib import admin

from apps.operations.models import AuditLog, IntegrationEvent, Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["title", "recipient", "kind", "created_at", "read_at"]
    list_filter = ["kind", "created_at"]
    search_fields = ["title", "message", "recipient__username"]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["occurred_at", "actor", "action", "entity_type", "entity_id"]
    list_filter = ["action", "entity_type"]
    search_fields = ["entity_type", "entity_id"]
    readonly_fields = [field.name for field in AuditLog._meta.fields]


@admin.register(IntegrationEvent)
class IntegrationEventAdmin(admin.ModelAdmin):
    list_display = ["provider", "event_type", "status", "attempts", "received_at"]
    list_filter = ["provider", "status", "received_at"]
    search_fields = ["external_id", "event_type"]
