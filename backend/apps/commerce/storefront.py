from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.businesses.models import BusinessMembership
from apps.commerce.models import Order, OrderItem
from apps.core.exceptions import Conflict
from apps.customers.models import Customer
from apps.inventory.models import Product
from apps.inventory.views import catalog_with_available_stock


class CheckoutItemSerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=100)
    expected_unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00"), required=False,
    )
    expected_currency = serializers.ChoiceField(choices=["UZS", "USD"], required=False)


class CheckoutSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    phone = serializers.RegexField(r"^\+998[0-9]{9}$")
    address = serializers.CharField(max_length=500)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True)
    items = CheckoutItemSerializer(many=True, allow_empty=False, max_length=25)


class CheckoutThrottle(AnonRateThrottle):
    scope = "storefront_checkout"
    rate = "6/minute"


class StorefrontCheckoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CheckoutThrottle]

    @transaction.atomic
    def post(self, request):
        if not settings.STOREFRONT_CATALOG_ENABLED or not settings.STOREFRONT_ORDER_OWNER:
            raise NotFound()
        membership = (
            BusinessMembership.objects.select_for_update(of=("self",))
            .select_related("business", "user")
            .filter(
                business__slug="storepcshop", business__is_active=True,
                user__username=settings.STOREFRONT_ORDER_OWNER, user__is_active=True,
                is_active=True, role__in=[BusinessMembership.Role.ADMIN, BusinessMembership.Role.MANAGER],
            ).first()
        )
        if membership is None:
            raise NotFound()
        business = membership.business
        key = serializers.UUIDField().run_validation(request.headers.get("Idempotency-Key"))
        order_key = f"website:{key}"
        existing = Order.objects.filter(business=business, idempotency_key=order_key).first()
        if existing:
            return Response({"number": existing.number})

        payload = CheckoutSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        quantities = {}
        for item in values["items"]:
            product_id = item["product"]
            quantities[product_id] = quantities.get(product_id, 0) + item["quantity"]
        products = list(catalog_with_available_stock(Product.objects.filter(
            pk__in=quantities, business=business, active=True, show_in_storefront=True,
        )))
        if len(quantities) != len(products) or any(
            product.available_stock < quantities[product.pk] for product in products
        ):
            raise ValidationError({"items": "Товар недоступен или его остаток изменился."})
        products_by_id = {product.pk: product for product in products}
        for item in values["items"]:
            product = products_by_id[item["product"]]
            if (
                item.get("expected_unit_price", product.unit_price) != product.unit_price
                or item.get("expected_currency", product.currency) != product.currency
            ):
                raise Conflict(
                    "Цена товара изменилась. Проверьте корзину и подтвердите заказ ещё раз.",
                    code="cart_price_changed",
                )
        currencies = {product.currency for product in products}
        if len(currencies) != 1:
            raise ValidationError({"items": "Оформите товары с разной валютой отдельными заказами."})

        customer = Customer.objects.create(
            business=business, owner=membership.user, name=values["name"],
            phone=values["phone"], address=values["address"],
        )
        order = Order.objects.create(
            business=business, owner=membership.user, customer=customer,
            number=f"WEB-{timezone.now():%Y%m%d}-{uuid4().hex[:12].upper()}",
            idempotency_key=order_key, status=Order.Status.DRAFT,
            currency=currencies.pop(), notes=values.get("comment", ""),
        )
        OrderItem.objects.bulk_create([
            OrderItem(order=order, product=product, quantity=quantities[product.pk], unit_price=product.unit_price)
            for product in products
        ])
        return Response({"number": order.number}, status=status.HTTP_201_CREATED)
