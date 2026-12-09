from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.businesses.models import Business


class Category(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="categories"
    )
    name = models.CharField(max_length=120, unique=True)
    parent = models.ForeignKey(
        "self", blank=True, null=True, on_delete=models.SET_NULL, related_name="children"
    )
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Supplier(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="suppliers"
    )
    name = models.CharField(max_length=200, unique=True)
    contact_name = models.CharField(max_length=160, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    website = models.URLField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="products"
    )
    sku = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    category = models.ForeignKey(
        Category, blank=True, null=True, on_delete=models.SET_NULL, related_name="products"
    )
    supplier = models.ForeignKey(
        Supplier, blank=True, null=True, on_delete=models.SET_NULL, related_name="products"
    )
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    purchase_price = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )
    currency = models.CharField(max_length=3, default="UZS")
    barcode = models.CharField(max_length=80, blank=True)
    specifications = models.JSONField(default=dict, blank=True)
    active = models.BooleanField(default=True)
    show_in_storefront = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "sku"]
        indexes = [models.Index(fields=["active", "name"], name="product_active_name_idx")]
        constraints = [
            models.CheckConstraint(
                condition=Q(unit_price__gte=0), name="product_price_nonnegative"
            ),
            models.CheckConstraint(
                condition=Q(purchase_price__isnull=True) | Q(purchase_price__gte=0),
                name="product_purchase_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(currency__in=["UZS", "USD"]),
                name="product_currency_supported",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.sku})"


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="images"
    )
    image_url = models.URLField(max_length=1000)
    alt_text = models.CharField(max_length=200, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"Image for {self.product.sku}"


class CatalogPhoto(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    category = models.OneToOneField(
        Category, on_delete=models.CASCADE, related_name="uploaded_photo", null=True,
    )
    product_image = models.OneToOneField(
        ProductImage, on_delete=models.CASCADE, related_name="uploaded_photo", null=True,
    )
    data = models.BinaryField(editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(category__isnull=False, product_image__isnull=True)
                    | Q(category__isnull=True, product_image__isnull=False)
                ),
                name="catalog_photo_has_one_owner",
            ),
        ]


class Warehouse(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="warehouses"
    )
    name = models.CharField(max_length=160, unique=True)
    code = models.CharField(max_length=40, unique=True)
    address = models.TextField(blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class StockMovement(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="stock_movements"
    )
    class Kind(models.TextChoices):
        RECEIPT = "receipt", "Receipt"
        ISSUE = "issue", "Issue"
        ADJUSTMENT = "adjustment", "Adjustment"
        TRANSFER = "transfer", "Transfer"

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="stock_movements")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    quantity = models.PositiveIntegerField()
    source_warehouse = models.ForeignKey(
        Warehouse,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name="outgoing_movements",
    )
    destination_warehouse = models.ForeignKey(
        Warehouse,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name="incoming_movements",
    )
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    reference = models.CharField(max_length=120, blank=True)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="stock_movements",
    )
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        indexes = [
            models.Index(fields=["product", "occurred_at"], name="stock_product_date_idx"),
            models.Index(fields=["destination_warehouse", "product"], name="stock_wh_product_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="stock_quantity_positive"),
            models.CheckConstraint(
                condition=Q(unit_cost__isnull=True) | Q(unit_cost__gte=0),
                name="stock_cost_nonnegative",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        kind="receipt",
                        source_warehouse__isnull=True,
                        destination_warehouse__isnull=False,
                    )
                    | Q(
                        kind="issue",
                        source_warehouse__isnull=False,
                        destination_warehouse__isnull=True,
                    )
                    | (
                        Q(
                            kind="transfer",
                            source_warehouse__isnull=False,
                            destination_warehouse__isnull=False,
                        )
                        & ~Q(source_warehouse=F("destination_warehouse"))
                    )
                    | Q(
                        kind="adjustment",
                        source_warehouse__isnull=True,
                        destination_warehouse__isnull=False,
                    )
                    | Q(
                        kind="adjustment",
                        source_warehouse__isnull=False,
                        destination_warehouse__isnull=True,
                    )
                ),
                name="stock_movement_warehouses_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if self.source_warehouse_id == self.destination_warehouse_id and self.source_warehouse_id:
            raise ValidationError("A stock movement cannot use the same source and destination.")
        if self.kind == self.Kind.RECEIPT and (
            self.source_warehouse_id or not self.destination_warehouse_id
        ):
            raise ValidationError("A receipt needs only a destination warehouse.")
        if self.kind == self.Kind.ISSUE and (
            not self.source_warehouse_id or self.destination_warehouse_id
        ):
            raise ValidationError("An issue needs only a source warehouse.")
        if self.kind == self.Kind.TRANSFER and not (
            self.source_warehouse_id and self.destination_warehouse_id
        ):
            raise ValidationError("A transfer needs both source and destination warehouses.")

    def __str__(self):
        return f"{self.get_kind_display()}: {self.product} x {self.quantity}"
