from rest_framework import serializers

from apps.commerce.models import OrderItem
from apps.service.models import RepairRequest, Warranty


class WarrantySerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(
        source="order_item.product.name", read_only=True
    )
    order_number = serializers.CharField(
        source="order_item.order.number", read_only=True
    )

    class Meta:
        model = Warranty
        fields = [
            "id", "order_item", "order_number", "product_name", "serial_number",
            "starts_on", "ends_on", "terms", "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and hasattr(request, "business_membership"):
            self.fields["order_item"].queryset = OrderItem.objects.filter(
                order__business=request.business_membership.business
            ).select_related("order")

    def validate_order_item(self, item):
        request = self.context.get("request")
        if (
            request
            and item.order.business_id != request.business_membership.business_id
        ):
            raise serializers.ValidationError("Заказ относится к другому бизнесу.")
        return item

    def validate(self, attrs):
        start = attrs.get("starts_on", getattr(self.instance, "starts_on", None))
        end = attrs.get("ends_on", getattr(self.instance, "ends_on", None))
        if start and end and end < start:
            raise serializers.ValidationError(
                {"ends_on": "Дата окончания гарантии должна быть не раньше начала."}
            )
        return attrs


class RepairRequestSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    contact_name = serializers.SerializerMethodField()

    class Meta:
        model = RepairRequest
        fields = [
            "id", "number", "product", "product_name", "contact", "contact_name",
            "warranty", "status", "problem_description", "diagnosis", "resolution",
            "assigned_to", "received_at", "completed_at", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "number", "received_at", "created_at", "updated_at"]

    def get_contact_name(self, repair):
        if repair.contact_id is None:
            return ""
        return f"{repair.contact.first_name} {repair.contact.last_name}".strip()

    def validate(self, attrs):
        business = self.context["request"].business_membership.business
        product = attrs.get("product", getattr(self.instance, "product", None))
        contact = attrs.get("contact", getattr(self.instance, "contact", None))
        warranty = attrs.get("warranty", getattr(self.instance, "warranty", None))
        assigned_to = attrs.get(
            "assigned_to", getattr(self.instance, "assigned_to", None)
        )
        if product and product.business_id != business.pk:
            raise serializers.ValidationError(
                {"product": "Товар относится к другому бизнесу."}
            )
        if contact and contact.organization.business_id != business.pk:
            raise serializers.ValidationError(
                {"contact": "Контакт относится к другому бизнесу."}
            )
        if warranty and warranty.order_item.order.business_id != business.pk:
            raise serializers.ValidationError(
                {"warranty": "Гарантия относится к другому бизнесу."}
            )
        if warranty and product and warranty.order_item.product_id != product.pk:
            raise serializers.ValidationError(
                {"warranty": "Гарантия выдана на другой товар."}
            )
        if assigned_to and not assigned_to.business_memberships.filter(
            business=business, is_active=True
        ).exists():
            raise serializers.ValidationError(
                {"assigned_to": "Сотрудник не состоит в StorePCShop."}
            )
        return attrs
