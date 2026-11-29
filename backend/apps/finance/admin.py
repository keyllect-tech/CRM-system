from django.contrib import admin

from apps.finance.models import Expense, FinancialTransaction, Payment


@admin.register(FinancialTransaction)
class FinancialTransactionAdmin(admin.ModelAdmin):
    list_display = ["kind", "amount", "currency", "occurred_at", "reference", "recorded_by"]
    list_filter = ["kind", "currency", "occurred_at"]
    search_fields = ["reference", "description"]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["transaction", "order", "method", "status", "provider_reference"]
    list_filter = ["method", "status"]
    search_fields = ["provider_reference", "order__number"]


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ["category", "transaction", "supplier", "receipt_reference"]
    list_filter = ["category"]
    search_fields = ["receipt_reference", "transaction__description"]
