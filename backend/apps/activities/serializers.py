from rest_framework import serializers

from apps.activities.models import Activity
from apps.organizations.models import Contact, Organization
from apps.sales.models import Opportunity


class ActivitySerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(
        queryset=Organization.objects.none(), allow_null=True, required=False
    )
    contact = serializers.PrimaryKeyRelatedField(
        queryset=Contact.objects.none(), allow_null=True, required=False
    )
    opportunity = serializers.PrimaryKeyRelatedField(
        queryset=Opportunity.objects.none(), allow_null=True, required=False
    )

    class Meta:
        model = Activity
        fields = [
            "id", "kind", "subject", "description", "organization", "contact",
            "opportunity", "owner", "occurred_at", "created_at",
        ]
        read_only_fields = ["id", "owner", "created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            membership = getattr(request, "business_membership", None)
            if membership is not None:
                business = membership.business
                self.fields["organization"].queryset = Organization.objects.filter(
                    business=business
                )
                self.fields["contact"].queryset = Contact.objects.filter(
                    organization__business=business
                )
                self.fields["opportunity"].queryset = Opportunity.objects.filter(
                    business=business
                )

    def validate(self, attrs):
        organization = attrs.get("organization", getattr(self.instance, "organization", None))
        contact = attrs.get("contact", getattr(self.instance, "contact", None))
        opportunity = attrs.get("opportunity", getattr(self.instance, "opportunity", None))
        if not (organization or contact or opportunity):
            raise serializers.ValidationError("An activity must be linked to a CRM record.")
        if contact and organization and contact.organization_id != organization.id:
            raise serializers.ValidationError(
                {"contact": "Contact must belong to the selected organization."}
            )
        if opportunity and organization and opportunity.organization_id != organization.id:
            raise serializers.ValidationError(
                {"opportunity": "Opportunity must belong to the selected organization."}
            )
        if contact and opportunity and contact.organization_id != opportunity.organization_id:
            raise serializers.ValidationError(
                {"contact": "Contact and opportunity must belong to the same organization."}
            )
        return attrs
