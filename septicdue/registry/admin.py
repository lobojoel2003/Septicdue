from django.contrib import admin

from septicdue.registry.models import (
    DefaultLimit,
    Document,
    LabParameter,
    Owner,
    PermitLimit,
    Property,
    Requirement,
    ScheduleRule,
    System,
    SystemType,
)


@admin.register(Owner)
class OwnerAdmin(admin.ModelAdmin):
    list_display = ["name", "mailing_city", "email", "phone", "sms_opt_in"]
    list_filter = ["sms_opt_in"]
    search_fields = ["name", "email", "phone", "mailing_line1"]
    readonly_fields = ["phone_e164", "sms_opt_in_at", "sms_opt_out_at", "created_at", "updated_at"]


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ["parcel_id", "street_address", "city", "owner"]
    search_fields = ["parcel_id", "street_address", "city", "owner__name"]
    list_select_related = ["owner"]
    autocomplete_fields = ["owner"]


class ScheduleRuleInline(admin.TabularInline):
    model = ScheduleRule
    extra = 0


class DefaultLimitInline(admin.TabularInline):
    model = DefaultLimit
    extra = 0


@admin.register(SystemType)
class SystemTypeAdmin(admin.ModelAdmin):
    list_display = ["name", "advanced"]
    inlines = [ScheduleRuleInline, DefaultLimitInline]


@admin.register(LabParameter)
class LabParameterAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "unit", "sort_order"]
    list_editable = ["sort_order"]


class RequirementInline(admin.TabularInline):
    model = Requirement
    extra = 0
    readonly_fields = ["last_done_on", "next_due_on"]


class PermitLimitInline(admin.TabularInline):
    model = PermitLimit
    extra = 0


class DocumentInline(admin.TabularInline):
    model = Document
    extra = 0
    fields = ["kind", "title", "file", "dated_on"]


@admin.register(System)
class SystemAdmin(admin.ModelAdmin):
    list_display = ["permit_number", "property", "system_type", "status", "installed_on"]
    list_filter = ["status", "system_type"]
    search_fields = ["permit_number", "property__parcel_id", "property__street_address"]
    list_select_related = ["property", "system_type"]
    autocomplete_fields = ["property"]
    inlines = [RequirementInline, PermitLimitInline, DocumentInline]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if not change and not form.instance.requirements.exists():
            form.instance.apply_type_defaults()
        form.instance.recompute_schedule()
