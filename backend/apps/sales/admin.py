from django.contrib import admin

from apps.sales.models import Opportunity


@admin.register(Opportunity)
class OpportunityAdmin(admin.ModelAdmin):
    list_display = ["name", "organization", "stage", "amount", "owner"]
    list_filter = ["stage", "created_at"]
    search_fields = ["name", "organization__name"]
