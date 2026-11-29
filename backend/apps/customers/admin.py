from django.contrib import admin

from apps.customers.models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["name", "kind", "phone", "email", "owner", "created_at"]
    search_fields = ["name", "phone", "email"]
    list_filter = ["kind", "created_at"]
    readonly_fields = ["created_at", "updated_at"]
