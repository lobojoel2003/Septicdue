from django import forms
from django.contrib import admin
from django.template import TemplateSyntaxError

from septicdue.compliance.letters import validate_template_body
from septicdue.compliance.models import Letter, LetterBatch, LetterTemplate


class LetterTemplateForm(forms.ModelForm):
    class Meta:
        model = LetterTemplate
        fields = ["name", "stage", "heading", "body", "active"]

    def clean_body(self):
        body = self.cleaned_data["body"]
        try:
            validate_template_body(body)
        except TemplateSyntaxError as exc:
            raise forms.ValidationError(f"Template error: {exc}") from exc
        return body


@admin.register(LetterTemplate)
class LetterTemplateAdmin(admin.ModelAdmin):
    form = LetterTemplateForm
    list_display = ["name", "stage", "active", "updated_at"]
    list_filter = ["stage", "active"]


class LetterInline(admin.TabularInline):
    model = Letter
    extra = 0
    fields = ["system", "recipient_name", "stage", "heading"]
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(LetterBatch)
class LetterBatchAdmin(admin.ModelAdmin):
    list_display = ["__str__", "created_by", "mailed_on"]
    inlines = [LetterInline]
