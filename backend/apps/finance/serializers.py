from decimal import Decimal

from rest_framework import serializers

from apps.finance.models import Expense, FinancialTransaction
from apps.inventory.models import Supplier


class FinancialTransactionSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(
        source="expense.supplier.name", read_only=True, default=""
    )
    expense_category = serializers.CharField(
        source="expense.category", read_only=True, default=""
    )
    payment_method = serializers.CharField(
        source="payment.method", read_only=True, default=""
    )

    class Meta:
        model = FinancialTransaction
        fields = [
            "id", "kind", "amount", "currency", "occurred_at", "reference",
            "description", "recorded_by", "supplier_name", "expense_category",
            "payment_method", "created_at",
        ]


class ExpenseCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    currency = serializers.ChoiceField(choices=["UZS", "USD"], default="UZS")
    category = serializers.CharField(max_length=100)
    description = serializers.CharField(required=False, allow_blank=True, max_length=240)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)
    receipt_reference = serializers.CharField(
        required=False, allow_blank=True, max_length=160
    )
    supplier = serializers.PrimaryKeyRelatedField(
        queryset=Supplier.objects.none(), required=False, allow_null=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and hasattr(request, "business_membership"):
            self.fields["supplier"].queryset = Supplier.objects.filter(
                business=request.business_membership.business
            )

    def validate_category(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Укажите категорию расхода.")
        return value

    def validate(self, attrs):
        supplier = attrs.get("supplier")
        request = self.context.get("request")
        if (
            supplier
            and request
            and supplier.business_id != request.business_membership.business_id
        ):
            raise serializers.ValidationError(
                {"supplier": "Поставщик относится к другому бизнесу."}
            )
        return attrs
