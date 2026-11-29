from rest_framework import viewsets

from apps.businesses.permissions import HasBusinessCapability
from apps.sales.models import Opportunity
from apps.sales.serializers import OpportunitySerializer


class OpportunityViewSet(viewsets.ModelViewSet):
    serializer_class = OpportunitySerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "sales.view",
        "retrieve": "sales.view",
        "create": "sales.add",
        "update": "sales.change",
        "partial_update": "sales.change",
        "destroy": "sales.delete",
    }

    def get_queryset(self):
        return Opportunity.objects.filter(
            business=self.request.business_membership.business
        ).select_related(
            "organization", "primary_contact", "owner"
        )

    def perform_create(self, serializer):
        serializer.save(
            business=self.request.business_membership.business,
            owner=self.request.user,
        )
