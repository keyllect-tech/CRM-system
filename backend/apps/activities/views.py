from rest_framework import viewsets

from apps.businesses.models import BusinessMembership
from apps.businesses.permissions import HasBusinessCapability
from apps.activities.models import Activity
from apps.activities.serializers import ActivitySerializer


class ActivityViewSet(viewsets.ModelViewSet):
    serializer_class = ActivitySerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "operations.own.view",
        "retrieve": "operations.own.view",
        "create": "operations.own.add",
        "update": "operations.manage",
        "partial_update": "operations.manage",
        "destroy": "operations.manage",
    }

    def get_queryset(self):
        queryset = Activity.objects.filter(
            business=self.request.business_membership.business
        ).select_related("organization", "contact", "opportunity", "owner")
        if self.request.business_membership.role == BusinessMembership.Role.CASHIER:
            return queryset.filter(owner=self.request.user)
        return queryset

    def perform_create(self, serializer):
        serializer.save(
            business=self.request.business_membership.business,
            owner=self.request.user,
        )
