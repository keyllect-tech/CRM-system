from django.contrib import admin

from apps.inventory.models import Category, Product, StockMovement, Supplier, Warehouse


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["sku", "name", "category", "supplier", "unit_price", "active"]
    search_fields = ["sku", "name"]
    list_filter = ["active", "category"]


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ["product", "kind", "quantity", "source_warehouse", "destination_warehouse", "occurred_at"]
    list_filter = ["kind", "occurred_at"]
    search_fields = ["product__sku", "product__name", "reference"]


admin.site.register([Category, Supplier, Warehouse])
