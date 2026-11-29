from django.contrib import admin

from apps.service.models import RepairRequest, Warranty


@admin.register(Warranty)
class WarrantyAdmin(admin.ModelAdmin):
    list_display = ["order_item", "serial_number", "starts_on", "ends_on"]
    search_fields = ["serial_number", "order_item__product__sku"]


@admin.register(RepairRequest)
class RepairRequestAdmin(admin.ModelAdmin):
    list_display = ["number", "product", "contact", "status", "assigned_to", "received_at"]
    list_filter = ["status", "received_at"]
    search_fields = ["number", "product__sku", "contact__email"]
