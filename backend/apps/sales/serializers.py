from rest_framework import serializers

from apps.organizations.models import Contact, Organization
from apps.sales.models import Opportunity


class OpportunitySerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())
    primary_contact = serializers.PrimaryKeyRelatedField(
        queryset=Contact.objects.none(), allow_null=True, required=False
    )

    class Meta:
        model = Opportunity
        fields = [
            "id", "name", "organization", "primary_contact", "owner", "stage",
            "amount", "expected_close_date", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "owner", "created_at", "updated_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            membership = getattr(request, "business_membership", None)
            if membership is not None:
                self.fields["organization"].queryset = Organization.objects.filter(
                    business=membership.business
                )
                self.fields["primary_contact"].queryset = Contact.objects.filter(
                    organization__business=membership.business
                )

    def validate(self, attrs):
        organization = attrs.get("organization", getattr(self.instance, "organization", None))
        contact = attrs.get("primary_contact", getattr(self.instance, "primary_contact", None))
        if contact and organization and contact.organization_id != organization.id:
            raise serializers.ValidationError(
                {"primary_contact": "Contact must belong to the selected organization."}
            )
        return attrs
