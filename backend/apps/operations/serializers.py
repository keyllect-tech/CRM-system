from rest_framework import serializers

from apps.operations.models import AuditLog, Notification


class AuditLogSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(
        source="actor.username", read_only=True, default="Система"
    )

    class Meta:
        model = AuditLog
        fields = [
            "id", "actor", "actor_username", "action", "entity_type", "entity_id",
            "changes", "ip_address", "occurred_at",
        ]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            "id", "kind", "title", "message", "target_url", "created_at", "read_at",
        ]
        read_only_fields = fields
