from rest_framework import viewsets
from django.db.models import Q

from apps.businesses.permissions import HasBusinessCapability
from apps.customers.models import Customer
from apps.customers.serializers import CustomerSerializer


class CustomerViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerSerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "customers.view",
        "retrieve": "customers.view",
        "create": "customers.add",
        "update": "customers.change",
        "partial_update": "customers.change",
        "destroy": "customers.delete",
    }

    def get_queryset(self):
        queryset = Customer.objects.filter(
            business=self.request.business_membership.business
        ).select_related("owner")
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(phone__icontains=search)
                | Q(email__icontains=search)
            )
        return queryset

    def perform_create(self, serializer):
        serializer.save(
            business=self.request.business_membership.business,
            owner=self.request.user,
        )
