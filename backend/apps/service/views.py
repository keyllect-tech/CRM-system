from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.response import Response

from apps.businesses.permissions import HasBusinessCapability
from apps.service.models import RepairRequest, Warranty
from apps.service.serializers import RepairRequestSerializer, WarrantySerializer
from apps.operations.models import AuditLog


class WarrantyViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = WarrantySerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "service.view",
        "retrieve": "service.view",
        "create": "service.manage",
    }

    def get_queryset(self):
        return (
            Warranty.objects.filter(
                order_item__order__business=self.request.business_membership.business
            )
            .select_related("order_item__product", "order_item__order")
        )

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        warranty = serializer.save()
        AuditLog.objects.create(
            business=request.business_membership.business,
            actor=request.user,
            action=AuditLog.Action.CREATE,
            entity_type="Warranty",
            entity_id=str(warranty.pk),
            changes={"order_item_id": warranty.order_item_id},
        )
        return Response(
            self.get_serializer(warranty).data, status=status.HTTP_201_CREATED
        )


class RepairRequestViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = RepairRequestSerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "service.view",
        "retrieve": "service.view",
        "create": "service.manage",
        "update": "service.manage",
        "partial_update": "service.manage",
    }

    def get_queryset(self):
        return (
            RepairRequest.objects.filter(
                business=self.request.business_membership.business
            )
            .select_related("product", "contact", "warranty", "assigned_to")
        )

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save(
            business=self.request.business_membership.business,
            number=f"SR-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}",
            received_at=timezone.now(),
        )
        repair = serializer.instance
        AuditLog.objects.create(
            business=repair.business,
            actor=self.request.user,
            action=AuditLog.Action.CREATE,
            entity_type="RepairRequest",
            entity_id=str(repair.pk),
            changes={"number": repair.number, "status": repair.status},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        repair = serializer.save(
            completed_at=timezone.now()
            if serializer.validated_data.get("status")
            == RepairRequest.Status.COMPLETED
            else serializer.instance.completed_at
        )
        AuditLog.objects.create(
            business=repair.business,
            actor=self.request.user,
            action=AuditLog.Action.UPDATE,
            entity_type="RepairRequest",
            entity_id=str(repair.pk),
            changes={"status": repair.status},
        )
