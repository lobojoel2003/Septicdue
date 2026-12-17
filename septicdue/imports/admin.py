from django.contrib import admin

from septicdue.imports.models import ImportRun


@admin.register(ImportRun)
class ImportRunAdmin(admin.ModelAdmin):
    list_display = [
        "created_at",
        "filename",
        "file_format",
        "dry_run",
        "created",
        "updated",
        "skipped",
    ]
    readonly_fields = [f.name for f in ImportRun._meta.fields]

    def has_add_permission(self, request):
        return False
