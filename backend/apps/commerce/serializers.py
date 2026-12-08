from decimal import Decimal

from rest_framework import serializers

from apps.commerce.models import Order, OrderItem
from apps.customers.models import Customer
from apps.inventory.models import Product
from apps.businesses.models import BusinessMembership


class OrderItemSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    line_total = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True
    )

    class Meta:
        model = OrderItem
        fields = ["id", "product", "product_sku", "product_name", "quantity", "unit_price", "line_total"]


class OrderCreateItemSerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)


class OrderCreateSerializer(serializers.Serializer):
    customer = serializers.IntegerField(required=False, allow_null=True)
    currency = serializers.ChoiceField(choices=["UZS", "USD"], default="UZS")
    discount_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), default=Decimal("0")
    )
    initial_payment_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        default=Decimal("0"),
    )
    payment_method = serializers.ChoiceField(
        choices=["cash", "card", "bank_transfer", "other"],
        required=False,
        default="cash",
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    items = OrderCreateItemSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        business = self.context["request"].business_membership.business
        if (
            self.context["request"].business_membership.role
            == BusinessMembership.Role.CASHIER
            and attrs["discount_amount"] > 0
        ):
            raise serializers.ValidationError(
                {"discount_amount": "Кассир не может назначать скидку."}
            )
        customer_id = attrs.get("customer")
        if customer_id is not None and not Customer.objects.filter(
            pk=customer_id, business=business
        ).exists():
            raise serializers.ValidationError(
                {"customer": "Клиент не найден в StorePCShop."}
            )

        product_ids = {item["product"] for item in attrs["items"]}
        products = {
            product.pk: product
            for product in Product.objects.filter(
                pk__in=product_ids, business=business, active=True
            )
        }
        if len(products) != len(product_ids):
            raise serializers.ValidationError(
                {"items": "Один или несколько товаров недоступны."}
            )
        if any(product.currency != attrs["currency"] for product in products.values()):
            raise serializers.ValidationError(
                {"currency": "Валюта продажи должна совпадать с валютой товаров."}
            )
        subtotal = sum(
            (
                products[item["product"]].unit_price * item["quantity"]
                for item in attrs["items"]
            ),
            start=Decimal("0.00"),
        )
        if attrs["discount_amount"] > subtotal:
            raise serializers.ValidationError(
                {"discount_amount": "Скидка не может превышать сумму товаров."}
            )
        total = subtotal - attrs["discount_amount"]
        if attrs["initial_payment_amount"] > total:
            raise serializers.ValidationError(
                {"initial_payment_amount": "Оплата превышает итоговую сумму продажи."}
            )
        attrs["_subtotal"] = subtotal
        attrs["_total"] = total
        attrs["_products"] = products
        return attrs


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_phone = serializers.CharField(source="customer.phone", read_only=True)
    delivery_address = serializers.CharField(source="customer.address", read_only=True)
    owner_name = serializers.CharField(source="owner.get_full_name", read_only=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    paid_amount = serializers.SerializerMethodField()
    balance_due = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "number", "customer", "customer_name", "customer_phone", "delivery_address", "status", "currency",
            "discount_amount", "total", "paid_amount", "balance_due", "items",
            "owner", "owner_name", "notes", "placed_at", "created_at",
        ]

    def get_paid_amount(self, order):
        return sum(
            (
                payment.transaction.amount
                for payment in order.payments.all()
                if payment.status == "completed"
            ),
            start=Decimal("0.00"),
        )

    def get_balance_due(self, order):
        return order.total - self.get_paid_amount(order)


class OrderPaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    method = serializers.ChoiceField(choices=["cash", "card", "bank_transfer", "other"])
    reference = serializers.CharField(required=False, allow_blank=True, max_length=160)
