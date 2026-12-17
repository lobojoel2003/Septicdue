from django.contrib import admin

from septicdue.core.models import Jurisdiction


@admin.register(Jurisdiction)
class JurisdictionAdmin(admin.ModelAdmin):
    fieldsets = [
        (None, {"fields": ["name", "department", "program_name"]}),
        (
            "Mailing address",
            {"fields": ["address_line1", "address_line2", "city", "state", "postal_code"]},
        ),
        ("Contact", {"fields": ["phone", "email", "website"]}),
        ("Letters and texts", {"fields": ["signatory_name", "signatory_title", "sms_sender_name"]}),
    ]

    def has_add_permission(self, request):
        return not Jurisdiction.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.site_header = "Septicdue administration"
admin.site.site_title = "Septicdue"
admin.site.index_title = "Registry, schedules and settings"
