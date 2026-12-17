from django.contrib import admin

from septicdue.service.models import LabResult, Visit, VisitPhoto


class LabResultInline(admin.TabularInline):
    model = LabResult
    extra = 0


class VisitPhotoInline(admin.TabularInline):
    model = VisitPhoto
    extra = 0


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = [
        "__str__",
        "visit_date",
        "provider",
        "inspected",
        "sampled",
        "pumped",
        "condition",
        "has_exceedance",
        "status",
    ]
    list_filter = ["status", "condition", "has_exceedance", "provider"]
    search_fields = ["system__permit_number", "system__property__street_address"]
    date_hierarchy = "visit_date"
    list_select_related = ["system", "provider"]
    raw_id_fields = ["system"]
    inlines = [LabResultInline, VisitPhotoInline]
    readonly_fields = ["submitted_at", "has_exceedance"]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.refresh_exceedance()
