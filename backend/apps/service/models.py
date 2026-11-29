from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.businesses.models import Business
from apps.commerce.models import OrderItem
from apps.inventory.models import Product
from apps.organizations.models import Contact


class Warranty(models.Model):
    order_item = models.OneToOneField(
        OrderItem, on_delete=models.PROTECT, related_name="warranty"
    )
    serial_number = models.CharField(max_length=120, blank=True)
    starts_on = models.DateField()
    ends_on = models.DateField()
    terms = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(ends_on__gte=models.F("starts_on")), name="warranty_dates_valid")
        ]
        indexes = [models.Index(fields=["ends_on"], name="warranty_expiration_idx")]

    @property
    def product(self):
        return self.order_item.product

    def __str__(self):
        return f"Warranty: {self.order_item.product.sku} through {self.ends_on}"


class RepairRequest(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="repair_requests"
    )
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        DIAGNOSIS = "diagnosis", "Diagnosis"
        IN_PROGRESS = "in_progress", "In progress"
        WAITING_PARTS = "waiting_parts", "Waiting for parts"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=40, unique=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="repairs")
    contact = models.ForeignKey(
        Contact, blank=True, null=True, on_delete=models.SET_NULL, related_name="repairs"
    )
    warranty = models.ForeignKey(
        Warranty, blank=True, null=True, on_delete=models.SET_NULL, related_name="repairs"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    problem_description = models.TextField()
    diagnosis = models.TextField(blank=True)
    resolution = models.TextField(blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="assigned_repairs",
    )
    received_at = models.DateTimeField()
    completed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-received_at", "-id"]
        indexes = [models.Index(fields=["status", "received_at"], name="repair_status_date_idx")]

    def clean(self):
        super().clean()
        if self.warranty_id and self.product_id:
            if self.warranty.order_item.product_id != self.product_id:
                raise ValidationError({"warranty": "Warranty must cover the repaired product."})

    def __str__(self):
        return f"{self.number}: {self.product.sku}"
