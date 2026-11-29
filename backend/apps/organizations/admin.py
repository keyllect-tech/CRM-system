from django.contrib import admin

from apps.organizations.models import Contact, Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "created_at"]
    search_fields = ["name", "website"]
    list_filter = ["created_at"]


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ["last_name", "first_name", "organization", "email", "owner"]
    search_fields = ["first_name", "last_name", "email", "organization__name"]
    list_filter = ["created_at"]
