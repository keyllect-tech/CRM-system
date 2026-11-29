from django.contrib import admin

from apps.activities.models import Activity


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ["subject", "kind", "owner", "occurred_at"]
    list_filter = ["kind", "occurred_at"]
    search_fields = ["subject", "description"]
