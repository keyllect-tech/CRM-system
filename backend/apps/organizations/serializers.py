from rest_framework import serializers

from apps.organizations.models import Contact, Organization


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "website", "phone", "owner", "created_at", "updated_at"]
        read_only_fields = ["id", "owner", "created_at", "updated_at"]


class ContactSerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())

    class Meta:
        model = Contact
        fields = [
            "id", "organization", "first_name", "last_name", "email", "phone",
            "title", "owner", "created_at", "updated_at",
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
