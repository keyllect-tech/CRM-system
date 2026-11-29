from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.businesses.models import Business
from apps.commerce.models import Order


class FinancialTransaction(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="financial_transactions"
    )
    class Kind(models.TextChoices):
        PAYMENT = "payment", "Payment"
        EXPENSE = "expense", "Expense"
        REFUND = "refund", "Refund"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="UZS")
    occurred_at = models.DateTimeField()
    reference = models.CharField(max_length=120, blank=True)
    description = models.CharField(max_length=240, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="financial_transactions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        indexes = [
            models.Index(fields=["kind", "occurred_at"], name="finance_kind_date_idx"),
            models.Index(fields=["currency", "occurred_at"], name="finance_currency_date_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="finance_amount_positive")
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount} {self.currency}"


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        BANK_TRANSFER = "bank_transfer", "Bank transfer"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    transaction = models.OneToOneField(
        FinancialTransaction, on_delete=models.PROTECT, related_name="payment"
    )
    order = models.ForeignKey(
        Order, blank=True, null=True, on_delete=models.PROTECT, related_name="payments"
    )
    method = models.CharField(max_length=20, choices=Method.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    provider_reference = models.CharField(max_length=160, blank=True)
    idempotency_key = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "idempotency_key"],
                condition=Q(order__isnull=False) & ~Q(idempotency_key=""),
                name="payment_order_idempotency_uniq",
            )
        ]

    def clean(self):
        super().clean()
        if self.transaction_id and self.transaction.kind not in {
            FinancialTransaction.Kind.PAYMENT,
            FinancialTransaction.Kind.REFUND,
        }:
            from django.core.exceptions import ValidationError

            raise ValidationError({"transaction": "Payment requires a payment or refund transaction."})

    def __str__(self):
        return f"{self.transaction} ({self.status})"


class Expense(models.Model):
    transaction = models.OneToOneField(
        FinancialTransaction, on_delete=models.PROTECT, related_name="expense"
    )
    category = models.CharField(max_length=100)
    supplier = models.ForeignKey(
        "inventory.Supplier",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="expenses",
    )
    receipt_reference = models.CharField(max_length=160, blank=True)

    def clean(self):
        super().clean()
        if self.transaction_id and self.transaction.kind != FinancialTransaction.Kind.EXPENSE:
            from django.core.exceptions import ValidationError

            raise ValidationError({"transaction": "Expense requires an expense transaction."})

    def __str__(self):
        return f"{self.category}: {self.transaction}"
