from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.businesses.permissions import HasBusinessCapability, IsActiveBusinessMember
from apps.operations.models import AuditLog, Notification
from apps.operations.serializers import AuditLogSerializer, NotificationSerializer


class AuditLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {"list": "audit.view", "retrieve": "audit.view"}

    def get_queryset(self):
        return (
            AuditLog.objects.filter(
                business=self.request.business_membership.business
            )
            .select_related("actor")
        )


class NotificationViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    serializer_class = NotificationSerializer
    permission_classes = [IsActiveBusinessMember]

    def get_queryset(self):
        return Notification.objects.filter(
            business=self.request.business_membership.business,
            recipient=self.request.user,
        )

    @action(detail=True, methods=["post"], url_path="read")
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(self.get_serializer(notification).data, status=status.HTTP_200_OK)
