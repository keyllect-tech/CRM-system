from django.contrib import admin

from apps.commerce.models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["number", "customer", "status", "currency", "owner"]
    list_filter = ["status", "currency", "created_at"]
    search_fields = ["number", "customer__name"]
    inlines = [OrderItemInline]
