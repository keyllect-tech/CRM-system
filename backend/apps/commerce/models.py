from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.businesses.models import Business
from apps.inventory.models import Product
from apps.customers.models import Customer


class Order(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="orders"
    )
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        CONFIRMED = "confirmed", "Confirmed"
        FULFILLED = "fulfilled", "Fulfilled"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=40, unique=True)
    idempotency_key = models.CharField(max_length=128, blank=True, default="")
    customer = models.ForeignKey(
        Customer, blank=True, null=True, on_delete=models.PROTECT, related_name="orders"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    currency = models.CharField(max_length=3, default="UZS")
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders"
    )
    notes = models.TextField(blank=True)
    placed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["owner", "status"], name="order_owner_status_idx")]
        constraints = [
            models.CheckConstraint(
                condition=Q(discount_amount__gte=0),
                name="order_discount_nonnegative",
            ),
            models.UniqueConstraint(
                fields=["business", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="order_business_idempotency_uniq",
            ),
        ]

    @property
    def total(self):
        subtotal = sum(
            (item.line_total for item in self.items.all()), start=Decimal("0.00")
        )
        return subtotal - self.discount_amount

    def __str__(self):
        return self.number


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="order_items")
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="order_item_quantity_positive"),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0), name="order_item_price_nonnegative"
            ),
        ]
        indexes = [models.Index(fields=["order", "product"], name="order_item_product_idx")]

    @property
    def line_total(self):
        return self.quantity * self.unit_price

    def clean(self):
        super().clean()
        if self.quantity <= 0:
            raise ValidationError({"quantity": "Quantity must be greater than zero."})

    def __str__(self):
        return f"{self.order.number}: {self.product.sku} x {self.quantity}"
