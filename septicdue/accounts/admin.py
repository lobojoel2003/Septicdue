from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from septicdue.accounts.models import Provider, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ["username", "email", "first_name", "last_name", "role", "provider", "is_active"]
    list_filter = ["role", "provider", "is_active", "is_staff", "is_superuser"]
    fieldsets = (
        *BaseUserAdmin.fieldsets,
        ("Septicdue", {"fields": ["role", "provider", "phone"]}),
    )
    add_fieldsets = (
        *BaseUserAdmin.add_fieldsets,
        ("Septicdue", {"fields": ["role", "provider", "email", "first_name", "last_name"]}),
    )


class ProviderUserInline(admin.TabularInline):
    model = User
    fields = ["username", "first_name", "last_name", "email", "is_active"]
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Provider)
class ProviderAdmin(admin.ModelAdmin):
    list_display = ["name", "license_number", "license_expires_on", "phone", "active"]
    list_filter = ["active"]
    search_fields = ["name", "license_number", "email", "phone"]
    inlines = [ProviderUserInline]
