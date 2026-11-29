from rest_framework import viewsets

from apps.businesses.permissions import HasBusinessCapability
from apps.organizations.models import Contact, Organization
from apps.organizations.serializers import ContactSerializer, OrganizationSerializer


class OrganizationViewSet(viewsets.ModelViewSet):
    serializer_class = OrganizationSerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "counterparties.view",
        "retrieve": "counterparties.view",
        "create": "counterparties.add",
        "update": "counterparties.change",
        "partial_update": "counterparties.change",
        "destroy": "counterparties.delete",
    }

    def get_queryset(self):
        return Organization.objects.filter(
            business=self.request.business_membership.business
        ).select_related("owner")

    def perform_create(self, serializer):
        serializer.save(
            business=self.request.business_membership.business,
            owner=self.request.user,
        )


class ContactViewSet(viewsets.ModelViewSet):
    serializer_class = ContactSerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = OrganizationViewSet.capabilities_by_action

    def get_queryset(self):
        return Contact.objects.filter(
            organization__business=self.request.business_membership.business
        ).select_related("organization", "owner")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
