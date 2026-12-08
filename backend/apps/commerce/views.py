import hashlib
from decimal import Decimal
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.db.models import Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.commerce.models import Order, OrderItem
from apps.commerce.permissions import OrderAccessPermission
from apps.commerce.serializers import (
    OrderCreateSerializer,
    OrderPaymentSerializer,
    OrderSerializer,
)
from apps.finance.models import FinancialTransaction, Payment
from apps.inventory.models import Product, StockMovement, Warehouse
from apps.operations.models import AuditLog


class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [OrderAccessPermission]
    serializer_class = OrderSerializer

    def get_queryset(self):
        membership = self.request.business_membership
        queryset = (
            Order.objects.filter(business=membership.business)
            .select_related("customer", "owner")
            .prefetch_related("items__product", "payments__transaction")
        )
        if membership.role == "CASHIER":
            queryset = queryset.filter(owner=self.request.user)
        return queryset

    def create(self, request, *args, **kwargs):
        key = request.headers.get("Idempotency-Key", "").strip()
        if not key or len(key) > 128:
            raise ValidationError(
                {"Idempotency-Key": "Укажите уникальный ключ запроса (1–128 символов)."}
            )
        business = request.business_membership.business
        existing = Order.objects.filter(
            business=business, idempotency_key=key
        ).first()
        if existing:
            self.check_object_permissions(request, existing)
            return Response(self.get_serializer(existing).data, status=status.HTTP_200_OK)

        payload = OrderCreateSerializer(data=request.data, context={"request": request})
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        product_ids = values["_products"].keys()

        with transaction.atomic():
            locked_products = list(
                Product.objects.select_for_update()
                .filter(pk__in=product_ids, business=business, active=True)
                .order_by("pk")
            )
            if len(locked_products) != len(product_ids):
                raise ValidationError({"items": "Состав продажи изменился. Обновите товары."})

            existing = Order.objects.filter(
                business=business, idempotency_key=key
            ).first()
            if existing:
                self.check_object_permissions(request, existing)
                return Response(
                    self.get_serializer(existing).data, status=status.HTTP_200_OK
                )

            warehouses = list(
                Warehouse.objects.select_for_update().filter(
                    business=business, active=True
                )
            )
            if len(warehouses) != 1:
                raise ValidationError(
                    "Для оформления продажи должен быть настроен ровно один активный склад."
                )
            warehouse = warehouses[0]
            products = {product.pk: product for product in locked_products}
            requested_quantities = {}
            for item in values["items"]:
                product_id = item["product"]
                requested_quantities[product_id] = (
                    requested_quantities.get(product_id, 0) + item["quantity"]
                )
            for product_id, quantity in requested_quantities.items():
                available = self._stock_balance(business, products[product_id], warehouse)
                if available < quantity:
                    raise ValidationError(
                        {
                            "items": (
                                f"Недостаточно товара {products[product_id].sku}. "
                                f"Доступно: {available}."
                            )
                        }
                    )

            customer_id = values.get("customer")
            subtotal = sum(
                (
                    products[item["product"]].unit_price * item["quantity"]
                    for item in values["items"]
                ),
                start=Decimal("0.00"),
            )
            total = subtotal - values["discount_amount"]
            order = Order(
                business=business,
                number=f"SP-{timezone.now():%Y%m%d}-{uuid4().hex[:8].upper()}",
                idempotency_key=key,
                customer_id=customer_id,
                status=Order.Status.FULFILLED,
                currency=values["currency"],
                discount_amount=values["discount_amount"],
                owner=request.user,
                notes=values.get("notes", ""),
                placed_at=timezone.now(),
            )
            try:
                with transaction.atomic():
                    order.save()
                    OrderItem.objects.bulk_create(
                        [
                            OrderItem(
                                order=order,
                                product=products[item["product"]],
                                quantity=item["quantity"],
                                unit_price=products[item["product"]].unit_price,
                            )
                            for item in values["items"]
                        ]
                    )
                    StockMovement.objects.bulk_create(
                        [
                            StockMovement(
                                business=business,
                                product=products[product_id],
                                kind=StockMovement.Kind.ISSUE,
                                quantity=quantity,
                                source_warehouse=warehouse,
                                reference=order.number,
                                note="Списание при продаже",
                                created_by=request.user,
                                occurred_at=order.placed_at,
                            )
                            for product_id, quantity in requested_quantities.items()
                        ]
                    )
                    initial_payment = values["initial_payment_amount"]
                    if initial_payment > 0:
                        transaction_record = FinancialTransaction.objects.create(
                            business=business,
                            kind=FinancialTransaction.Kind.PAYMENT,
                            amount=initial_payment,
                            currency=order.currency,
                            occurred_at=order.placed_at,
                            reference=order.number,
                            description="Оплата при оформлении продажи",
                            recorded_by=request.user,
                        )
                        Payment.objects.create(
                            transaction=transaction_record,
                            order=order,
                            method=values["payment_method"],
                            status=Payment.Status.COMPLETED,
                            idempotency_key=hashlib.sha256(
                                f"{key}:initial".encode("utf-8")
                            ).hexdigest(),
                        )
                    AuditLog.objects.create(
                        business=business,
                        actor=request.user,
                        action=AuditLog.Action.CREATE,
                        entity_type="Order",
                        entity_id=str(order.pk),
                        changes={
                            "number": order.number,
                            "total": str(total),
                            "items": len(values["items"]),
                            "discount_amount": str(order.discount_amount),
                        },
                    )
            except IntegrityError:
                existing = Order.objects.filter(
                    business=business, idempotency_key=key
                ).first()
                if existing:
                    return Response(
                        self.get_serializer(existing).data, status=status.HTTP_200_OK
                    )
                raise

            order = self.get_queryset().get(pk=order.pk)
            return Response(
                self.get_serializer(order).data, status=status.HTTP_201_CREATED
            )

    def _locked_website_order(self, order_id):
        order = self.get_object()
        if not order.idempotency_key.startswith("website:"):
            raise ValidationError("Этот заказ оформлен вне сайта.")
        return Order.objects.select_for_update().get(pk=order_id, business=order.business)

    @action(detail=True, methods=["post"], url_path="fulfill-website")
    @transaction.atomic
    def fulfill_website(self, request, pk=None):
        order = self._locked_website_order(pk)
        if order.status == Order.Status.FULFILLED:
            return Response(self.get_serializer(order).data)
        if order.status != Order.Status.DRAFT:
            raise ValidationError("Этот заказ уже не ожидает обработки.")
        items = list(order.items.all())
        products = {
            product.pk: product for product in
            Product.objects.select_for_update().filter(
                pk__in=[item.product_id for item in items], business=order.business, active=True,
            ).order_by("pk")
        }
        warehouses = list(Warehouse.objects.select_for_update().filter(business=order.business, active=True))
        if len(warehouses) != 1:
            raise ValidationError("Для продажи должен быть настроен ровно один активный склад.")
        warehouse = warehouses[0]
        quantities = {}
        for item in items:
            quantities[item.product_id] = quantities.get(item.product_id, 0) + item.quantity
        for product_id, quantity in quantities.items():
            product = products.get(product_id)
            if not product or self._stock_balance(order.business, product, warehouse) < quantity:
                raise ValidationError("Остатков недостаточно для проведения заказа.")
        order.placed_at = timezone.now()
        StockMovement.objects.bulk_create([
            StockMovement(
                business=order.business, product=products[product_id], kind=StockMovement.Kind.ISSUE,
                quantity=quantity, source_warehouse=warehouse, reference=order.number,
                note="Продажа с сайта", created_by=request.user, occurred_at=order.placed_at,
            )
            for product_id, quantity in quantities.items()
        ])
        order.status = Order.Status.FULFILLED
        order.save(update_fields=["status", "placed_at", "updated_at"])
        AuditLog.objects.create(
            business=order.business, actor=request.user, action=AuditLog.Action.UPDATE,
            entity_type="Order", entity_id=str(order.pk), changes={"status": order.status},
        )
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"], url_path="cancel-website")
    @transaction.atomic
    def cancel_website(self, request, pk=None):
        order = self._locked_website_order(pk)
        if order.status == Order.Status.CANCELLED:
            return Response(self.get_serializer(order).data)
        if order.status != Order.Status.DRAFT:
            raise ValidationError("Этот заказ уже не ожидает обработки.")
        order.status = Order.Status.CANCELLED
        order.save(update_fields=["status", "updated_at"])
        AuditLog.objects.create(
            business=order.business, actor=request.user, action=AuditLog.Action.UPDATE,
            entity_type="Order", entity_id=str(order.pk), changes={"status": order.status},
        )
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"], url_path="payments")
    @transaction.atomic
    def payment(self, request, pk=None):
        order = self.get_object()
        key = request.headers.get("Idempotency-Key", "").strip()
        if not key or len(key) > 128:
            raise ValidationError(
                {"Idempotency-Key": "Укажите уникальный ключ запроса (1–128 символов)."}
            )
        existing = Payment.objects.filter(order=order, idempotency_key=key).first()
        if existing:
            return Response(
                self.get_serializer(order).data, status=status.HTTP_200_OK
            )

        order = Order.objects.select_for_update().get(
            pk=order.pk, business=request.business_membership.business
        )
        if order.idempotency_key.startswith("website:") and order.status != Order.Status.FULFILLED:
            raise ValidationError("Сначала проведите заказ с сайта.")
        existing = Payment.objects.filter(order=order, idempotency_key=key).first()
        if existing:
            order = self.get_queryset().get(pk=order.pk)
            return Response(
                self.get_serializer(order).data, status=status.HTTP_200_OK
            )
        payload = OrderPaymentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        amount = payload.validated_data["amount"]
        paid = Payment.objects.filter(
            order=order, status=Payment.Status.COMPLETED
        ).aggregate(
            total=Coalesce(Sum("transaction__amount"), Value(Decimal("0.00")))
        )["total"]
        remaining = order.total - paid
        if amount > remaining:
            raise ValidationError(
                {"amount": f"Сумма превышает задолженность {remaining} {order.currency}."}
            )

        with transaction.atomic():
            financial = FinancialTransaction.objects.create(
                business=order.business,
                kind=FinancialTransaction.Kind.PAYMENT,
                amount=amount,
                currency=order.currency,
                occurred_at=timezone.now(),
                reference=order.number,
                description="Оплата заказа",
                recorded_by=request.user,
            )
            Payment.objects.create(
                transaction=financial,
                order=order,
                method=payload.validated_data["method"],
                status=Payment.Status.COMPLETED,
                provider_reference=payload.validated_data.get("reference", ""),
                idempotency_key=key,
            )
            AuditLog.objects.create(
                business=order.business,
                actor=request.user,
                action=AuditLog.Action.CREATE,
                entity_type="Payment",
                entity_id=str(financial.pk),
                changes={"order": order.number, "amount": str(amount)},
            )
        order = self.get_queryset().get(pk=order.pk)
        return Response(self.get_serializer(order).data, status=status.HTTP_201_CREATED)

    @staticmethod
    def _stock_balance(business, product, warehouse):
        inbound = (
            StockMovement.objects.filter(
                business=business,
                product=product,
                destination_warehouse=warehouse,
            ).aggregate(total=Coalesce(Sum("quantity"), Value(0)))["total"]
        )
        outbound = (
            StockMovement.objects.filter(
                business=business,
                product=product,
                source_warehouse=warehouse,
            ).aggregate(total=Coalesce(Sum("quantity"), Value(0)))["total"]
        )
        return inbound - outbound
